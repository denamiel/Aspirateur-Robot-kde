#include <QObject>
#include <cstdio>
#include <QProcess>
#include <QTimer>
#include <QJsonDocument>
#include <QJsonObject>
#include <QQmlExtensionPlugin>
#include <QtQml/qqml.h>

class RobotController : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool busy READ busy NOTIFY changed)
    Q_PROPERTY(bool available READ available NOTIFY changed)
    Q_PROPERTY(bool manualRefreshRequired READ manualRefreshRequired NOTIFY changed)
    Q_PROPERTY(int battery READ battery NOTIFY changed)
    Q_PROPERTY(QString name READ name NOTIFY changed)
    Q_PROPERTY(QString status READ status NOTIFY changed)
    Q_PROPERTY(QString message READ message NOTIFY changed)
public:
    explicit RobotController(QObject *parent = nullptr): QObject(parent) {
        timer.setSingleShot(true);
        timer.setInterval(85000);
        connect(&timer, &QTimer::timeout, this, [this] {
            timedOut = true;
            process.kill();
        });
        connect(&process, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
            if (error == QProcess::FailedToStart) {
                timer.stop();
                active = false;
                fail(tr("Le moteur du widget est indisponible."));
            }
        });
        connect(&process, qOverload<int,QProcess::ExitStatus>(&QProcess::finished),
                this, [this](int exitCode,QProcess::ExitStatus exitStatus) {
            timer.stop();
            active = false;
            if (timedOut || exitStatus != QProcess::NormalExit) {
                fail(inFlightAction ? tr("Connexion interrompue après demande de commande : résultat non confirmé. Vérifie le robot puis actualise manuellement.") : tr("Connexion interrompue ; actualise pour réessayer."));
                return;
            }
            auto doc = QJsonDocument::fromJson(process.readAllStandardOutput());
            if (!doc.isObject()) {
                fail(tr("Réponse du moteur invalide."));
                return;
            }
            const auto o = doc.object();
            const auto outcome = o.value("outcome").toString();
            const bool known = inFlightAction ? (outcome == QStringLiteral("observed") || outcome == QStringLiteral("already")) : outcome == QStringLiteral("read");
            if (!known || exitCode != 0 || !o.value("ok").toBool()) {
                if (outcome == QStringLiteral("unconfirmed")) manualRequired = true;
                // A proven local refusal precedes any command attempt. Do
                // not lift an existing uncertainty lock, but do not create
                // a new one for this unsent request either.
                fail(o.value("message").toString(tr("État du robot non vérifié.")), outcome != QStringLiteral("not_sent"));
                return;
            }
            robotName = o.value("name").toString(tr("Aspirateur"));
            robotStatus = o.value("status").toString(tr("État inconnu"));
            charge = o.value("battery").toInt(-1);
            if (charge < 0 || charge > 100) charge = -1;
            detail = o.value("message").toString();
            valid = true;
            manualRequired = false;
            emit changed();
        });
    }
    ~RobotController() override {
        if (process.state() != QProcess::NotRunning) {
            process.kill();
            process.waitForFinished(1000);
        }
    }
    bool busy() const { return active; }
    bool available() const { return valid; }
    bool manualRefreshRequired() const { return manualRequired; }
    int battery() const { return charge; }
    QString name() const { return robotName; }
    QString status() const { return robotStatus; }
    QString message() const { return detail; }

    // Explicit smoke-test marker independent of KDE's journal logging.
    Q_INVOKABLE void reportSmoke(const QString &stage) const {
        if (qEnvironmentVariableIntValue("ASPIRATEUR_WIDGET_SMOKE_TEST") != 1) return;
        if (stage == QStringLiteral("root") || stage == QStringLiteral("controls")) {
            std::fprintf(stderr, "AspirateurWidget smoke: %s\n", qPrintable(stage));
            std::fflush(stderr);
        }
    }
    Q_INVOKABLE void refresh() { start({"--manual-refresh"}); }
    Q_INVOKABLE void automaticRefresh() { if (!manualRequired) start({"--automatic"}); }
    Q_INVOKABLE void command(const QString &action) {
        if (!valid || !QStringList{"start","pause","resume","stop","dock"}.contains(action)) return;
        start({"--action",action});
    }
signals:
    void changed();
private:
    void start(const QStringList &args) {
        if (active || process.state() != QProcess::NotRunning) return;
        active = true;
        timedOut = false;
        inFlightAction = args.contains("--action");
        detail = tr("Connexion locale…");
        emit changed();
        process.setProgram("/usr/libexec/aspirateur-robot-kde-widget-helper");
        process.setArguments(args);
        process.start();
        timer.start();
    }
    void fail(const QString &text, bool markActionUncertain = true) {
        valid = false;
        if (inFlightAction && markActionUncertain) manualRequired = true;
        charge = -1;
        robotStatus = tr("État non vérifié");
        detail = text;
        emit changed();
    }
    QProcess process;
    QTimer timer;
    bool active = false, timedOut = false, valid = false, inFlightAction = false, manualRequired = false;
    int charge = -1;
    QString robotName = tr("Aspirateur");
    QString robotStatus = tr("En attente");
    QString detail = tr("Connexion locale, aucune action automatique.");
};

class AspirateurPlugin : public QQmlExtensionPlugin {
    Q_OBJECT
    Q_PLUGIN_METADATA(IID QQmlExtensionInterface_iid)
public:
    void registerTypes(const char *uri) override {
        qmlRegisterType<RobotController>(uri, 1, 0, "RobotController");
    }
};

#include "controller.moc"
