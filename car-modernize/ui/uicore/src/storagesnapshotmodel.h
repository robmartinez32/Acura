#pragma once

#include <QObject>
#include <QStringList>
#include <QTimer>

class StorageSnapshotModel final : public QObject {
  Q_OBJECT
  Q_PROPERTY(QString snapshotPath READ snapshotPath WRITE setSnapshotPath NOTIFY snapshotPathChanged)
  Q_PROPERTY(int telemetrySamples READ telemetrySamples NOTIFY snapshotChanged)
  Q_PROPERTY(int alerts READ alerts NOTIFY snapshotChanged)
  Q_PROPERTY(int trips READ trips NOTIFY snapshotChanged)
  Q_PROPERTY(int activeTrips READ activeTrips NOTIFY snapshotChanged)
  Q_PROPERTY(QString lastAlertCode READ lastAlertCode NOTIFY snapshotChanged)
  Q_PROPERTY(QString lastAlertMessage READ lastAlertMessage NOTIFY snapshotChanged)
  Q_PROPERTY(QString lastTripId READ lastTripId NOTIFY snapshotChanged)
  Q_PROPERTY(double lastTripDistanceMiles READ lastTripDistanceMiles NOTIFY snapshotChanged)
  Q_PROPERTY(bool lastTripActive READ lastTripActive NOTIFY snapshotChanged)
  Q_PROPERTY(QStringList recentAlertLines READ recentAlertLines NOTIFY snapshotChanged)
  Q_PROPERTY(QStringList recentTripLines READ recentTripLines NOTIFY snapshotChanged)
  Q_PROPERTY(int telemetryRetentionDays READ telemetryRetentionDays NOTIFY snapshotChanged)
  Q_PROPERTY(int tripRetentionDays READ tripRetentionDays NOTIFY snapshotChanged)
  Q_PROPERTY(int alertRetentionDays READ alertRetentionDays NOTIFY snapshotChanged)
  Q_PROPERTY(qint64 timestampMs READ timestampMs NOTIFY snapshotChanged)

 public:
  explicit StorageSnapshotModel(QObject *parent = nullptr);

  QString snapshotPath() const;
  void setSnapshotPath(const QString &path);

  int telemetrySamples() const;
  int alerts() const;
  int trips() const;
  int activeTrips() const;
  QString lastAlertCode() const;
  QString lastAlertMessage() const;
  QString lastTripId() const;
  double lastTripDistanceMiles() const;
  bool lastTripActive() const;
  QStringList recentAlertLines() const;
  QStringList recentTripLines() const;
  int telemetryRetentionDays() const;
  int tripRetentionDays() const;
  int alertRetentionDays() const;
  qint64 timestampMs() const;

  Q_INVOKABLE void refreshNow();

 signals:
  void snapshotPathChanged();
  void snapshotChanged();

 private:
  void loadSnapshot();

  QString snapshotPath_;
  QTimer timer_;

  int telemetrySamples_ = 0;
  int alerts_ = 0;
  int trips_ = 0;
  int activeTrips_ = 0;
  QString lastAlertCode_ = QStringLiteral("none");
  QString lastAlertMessage_;
  QString lastTripId_ = QStringLiteral("none");
  double lastTripDistanceMiles_ = 0.0;
  bool lastTripActive_ = false;
  QStringList recentAlertLines_;
  QStringList recentTripLines_;
  int telemetryRetentionDays_ = 0;
  int tripRetentionDays_ = 0;
  int alertRetentionDays_ = 0;
  qint64 timestampMs_ = 0;
};
