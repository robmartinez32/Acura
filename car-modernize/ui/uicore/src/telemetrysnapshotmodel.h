#pragma once

#include <QObject>
#include <QTimer>

class TelemetrySnapshotModel final : public QObject {
  Q_OBJECT
  Q_PROPERTY(QString snapshotPath READ snapshotPath WRITE setSnapshotPath NOTIFY snapshotPathChanged)
  Q_PROPERTY(double speedMph READ speedMph NOTIFY snapshotChanged)
  Q_PROPERTY(double speedConfidence READ speedConfidence NOTIFY snapshotChanged)
  Q_PROPERTY(double engineRpm READ engineRpm NOTIFY snapshotChanged)
  Q_PROPERTY(double engineRpmConfidence READ engineRpmConfidence NOTIFY snapshotChanged)
  Q_PROPERTY(double coolantTempC READ coolantTempC NOTIFY snapshotChanged)
  Q_PROPERTY(double coolantTempConfidence READ coolantTempConfidence NOTIFY snapshotChanged)
  Q_PROPERTY(double batteryVoltageV READ batteryVoltageV NOTIFY snapshotChanged)
  Q_PROPERTY(double batteryVoltageConfidence READ batteryVoltageConfidence NOTIFY snapshotChanged)
  Q_PROPERTY(double fuelLevelPct READ fuelLevelPct NOTIFY snapshotChanged)
  Q_PROPERTY(double fuelLevelConfidence READ fuelLevelConfidence NOTIFY snapshotChanged)
  Q_PROPERTY(bool obdConnected READ obdConnected NOTIFY snapshotChanged)
  Q_PROPERTY(QString obdLinkState READ obdLinkState NOTIFY snapshotChanged)
  Q_PROPERTY(double obdLastPollLatencyMs READ obdLastPollLatencyMs NOTIFY snapshotChanged)
  Q_PROPERTY(int obdSpeedPidAgeMs READ obdSpeedPidAgeMs NOTIFY snapshotChanged)
  Q_PROPERTY(int obdRpmPidAgeMs READ obdRpmPidAgeMs NOTIFY snapshotChanged)
  Q_PROPERTY(QString sourceSummary READ sourceSummary NOTIFY snapshotChanged)
  Q_PROPERTY(bool tripActive READ tripActive NOTIFY snapshotChanged)
  Q_PROPERTY(double tripDistanceMiles READ tripDistanceMiles NOTIFY snapshotChanged)
  Q_PROPERTY(double tripDurationMinutes READ tripDurationMinutes NOTIFY snapshotChanged)
  Q_PROPERTY(qint64 timestampMs READ timestampMs NOTIFY snapshotChanged)

 public:
  explicit TelemetrySnapshotModel(QObject *parent = nullptr);

  QString snapshotPath() const;
  void setSnapshotPath(const QString &path);

  double speedMph() const;
  double speedConfidence() const;
  double engineRpm() const;
  double engineRpmConfidence() const;
  double coolantTempC() const;
  double coolantTempConfidence() const;
  double batteryVoltageV() const;
  double batteryVoltageConfidence() const;
  double fuelLevelPct() const;
  double fuelLevelConfidence() const;
  bool obdConnected() const;
  QString obdLinkState() const;
  double obdLastPollLatencyMs() const;
  int obdSpeedPidAgeMs() const;
  int obdRpmPidAgeMs() const;
  QString sourceSummary() const;
  bool tripActive() const;
  double tripDistanceMiles() const;
  double tripDurationMinutes() const;
  qint64 timestampMs() const;

  Q_INVOKABLE void refreshNow();

 signals:
  void snapshotPathChanged();
  void snapshotChanged();

 private:
  void loadSnapshot();
  static QString normalizeSourceName(const QString &rawSource);

  QString snapshotPath_;
  QTimer timer_;

  double speedMph_ = 0.0;
  double speedConfidence_ = 0.0;
  double engineRpm_ = 0.0;
  double engineRpmConfidence_ = 0.0;
  double coolantTempC_ = 0.0;
  double coolantTempConfidence_ = 0.0;
  double batteryVoltageV_ = 0.0;
  double batteryVoltageConfidence_ = 0.0;
  double fuelLevelPct_ = 0.0;
  double fuelLevelConfidence_ = 0.0;
  bool obdConnected_ = false;
  QString obdLinkState_ = QStringLiteral("disabled");
  double obdLastPollLatencyMs_ = 0.0;
  int obdSpeedPidAgeMs_ = -1;
  int obdRpmPidAgeMs_ = -1;
  QString sourceSummary_ = QStringLiteral("none");
  bool tripActive_ = false;
  double tripDistanceMiles_ = 0.0;
  double tripDurationMinutes_ = 0.0;
  qint64 timestampMs_ = 0;
};
