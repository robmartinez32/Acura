#include <QGuiApplication>
#include <QQmlApplicationEngine>
#include <QQmlContext>

#include "headlightcontrolmodel.h"
#include "lightingcontrolmodel.h"
#include "servicehealthmodel.h"
#include "storagesnapshotmodel.h"
#include "telemetrysnapshotmodel.h"

int main(int argc, char *argv[]) {
  QGuiApplication app(argc, argv);

  QQmlApplicationEngine engine;
  ServiceHealthModel healthModel;
  StorageSnapshotModel storageModel;
  TelemetrySnapshotModel telemetryModel;
  LightingControlModel lightingControlModel;
  HeadlightControlModel headlightControlModel;
  engine.rootContext()->setContextProperty("serviceHealthModel", &healthModel);
  engine.rootContext()->setContextProperty("storageSnapshotModel", &storageModel);
  engine.rootContext()->setContextProperty("telemetrySnapshotModel", &telemetryModel);
  engine.rootContext()->setContextProperty("lightingControlModel", &lightingControlModel);
  engine.rootContext()->setContextProperty("headlightControlModel", &headlightControlModel);

  const QUrl url(u"qrc:/qt/qml/RetroCAR/qml/Main.qml"_qs);

  QObject::connect(
      &engine, &QQmlApplicationEngine::objectCreated, &app,
      [url](QObject *object, const QUrl &objectUrl) {
        if (!object && url == objectUrl) {
          QCoreApplication::exit(-1);
        }
      },
      Qt::QueuedConnection);

  engine.load(url);
  return app.exec();
}
