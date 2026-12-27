#include <QCoreApplication>
#include <QQmlEngine>
#include <QQmlComponent>
#include <QDebug>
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
    return 0;
}
