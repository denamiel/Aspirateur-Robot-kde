#include <QCoreApplication>
#include <QQmlEngine>
#include <QQmlComponent>
#include <QDebug>
#include <QElapsedTimer>
#include <QThread>
#include <QFile>
#include <QMetaObject>
#include <memory>
int main(int argc,char **argv) {
    QCoreApplication app(argc,argv);
    QQmlEngine engine;
    engine.addImportPath(QString::fromLocal8Bit(argv[1]));
    QQmlComponent component(&engine);
    component.setData("import org.denamiel.aspirateur 1.0\nRobotController {}",QUrl());
    std::unique_ptr<QObject> o(component.create());
    if (!o) { qWarning() << component.errors(); return 1; }
    if (o->property("battery").toInt()!=-1 || o->property("busy").toBool() || o->property("available").toBool()) return 2;
    qInfo() << "Plugin QML chargé, aucune action automatique";
    if (argc > 2 && QString::fromLocal8Bit(argv[2]) == "--fixture") {
        const auto waitIdle = [&] {
            QElapsedTimer deadline;
            deadline.start();
            while (o->property("busy").toBool() && deadline.elapsed() < 5000) {
                app.processEvents();
                QThread::msleep(5);
            }
            return !o->property("busy").toBool();
        };
        const auto calls = [&] {
            QFile f(qEnvironmentVariable("ASPIRATEUR_TEST_LOG"));
            if (!f.open(QIODevice::ReadOnly)) return QByteArray();
            return f.readAll();
        };
        if (!QMetaObject::invokeMethod(o.get(),"automaticRefresh") || !waitIdle()) return 3;
        if (!o->property("available").toBool() || !calls().contains("--automatic")) return 4;
        if (!QMetaObject::invokeMethod(o.get(),"command",Q_ARG(QString,QStringLiteral("stop"))) || !waitIdle()) return 11;
        if (o->property("available").toBool() || o->property("manualRefreshRequired").toBool()) return 12;
        if (!QMetaObject::invokeMethod(o.get(),"automaticRefresh") || !waitIdle()) return 13;
        if (!o->property("available").toBool() || o->property("manualRefreshRequired").toBool()) return 14;
        if (!QMetaObject::invokeMethod(o.get(),"command",Q_ARG(QString,QStringLiteral("pause"))) || !waitIdle()) return 5;
        if (o->property("available").toBool() || !o->property("manualRefreshRequired").toBool() || o->property("battery").toInt()!=-1) return 6;
        const auto previous = calls();
        if (!QMetaObject::invokeMethod(o.get(),"automaticRefresh") || !waitIdle() || calls()!=previous) return 7;
        if (!QMetaObject::invokeMethod(o.get(),"command",Q_ARG(QString,QStringLiteral("pause"))) || !waitIdle() || calls()!=previous) return 8;
        if (!QMetaObject::invokeMethod(o.get(),"refresh") || !waitIdle()) return 9;
        if (!o->property("available").toBool() || o->property("manualRefreshRequired").toBool() || calls().count("--action")!=2 || calls().count("--automatic")!=2 || calls().count("--manual-refresh")!=1 || calls().count('\n')!=5) return 10;
        qInfo() << "Contrôleur du widget : commande incertaine, aucun renvoi, actualisation automatique bloquée, reprise manuelle";
    }
    return 0;
}
