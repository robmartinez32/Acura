#include "telemetrysnapshotmodel.h"

#include <QFile>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QStringList>

namespace {
constexpr double kMpsToMph = 2.2369362920544;
constexpr double kMetersToMiles = 0.00062137119223733;
}  // namespace

TelemetrySnapshotModel::TelemetrySnapshotModel(QObject *parent) : QObject(parent) {
  snapshotPath_ = QStringLiteral("/run/retrocar/telemetry_snapshot.json");

  timer_.setInterval(500);
  connect(&timer_, &QTimer::timeout, this, &TelemetrySnapshotModel::loadSnapshot);
  timer_.start();

  loadSnapshot();
}

QString TelemetrySnapshotModel::snapshotPath() const { return snapshotPath_; }

void TelemetrySnapshotModel::setSnapshotPath(const QString &path) {
  if (snapshotPath_ == path) {
    return;
  }
  snapshotPath_ = path;
  emit snapshotPathChanged();
  loadSnapshot();
}

double TelemetrySnapshotModel::speedMph() const { return speedMph_; }
double TelemetrySnapshotModel::speedConfidence() const { return speedConfidence_; }
double TelemetrySnapshotModel::engineRpm() const { return engineRpm_; }
double TelemetrySnapshotModel::engineRpmConfidence() const { return engineRpmConfidence_; }
double TelemetrySnapshotModel::coolantTempC() const { return coolantTempC_; }
double TelemetrySnapshotModel::coolantTempConfidence() const { return coolantTempConfidence_; }
double TelemetrySnapshotModel::batteryVoltageV() const { return batteryVoltageV_; }
double TelemetrySnapshotModel::batteryVoltageConfidence() const { return batteryVoltageConfidence_; }
double TelemetrySnapshotModel::fuelLevelPct() const { return fuelLevelPct_; }
double TelemetrySnapshotModel::fuelLevelConfidence() const { return fuelLevelConfidence_; }
bool TelemetrySnapshotModel::obdConnected() const { return obdConnected_; }
QString TelemetrySnapshotModel::obdLinkState() const { return obdLinkState_; }
double TelemetrySnapshotModel::obdLastPollLatencyMs() const { return obdLastPollLatencyMs_; }
int TelemetrySnapshotModel::obdSpeedPidAgeMs() const { return obdSpeedPidAgeMs_; }
int TelemetrySnapshotModel::obdRpmPidAgeMs() const { return obdRpmPidAgeMs_; }
QString TelemetrySnapshotModel::sourceSummary() const { return sourceSummary_; }
bool TelemetrySnapshotModel::tripActive() const { return tripActive_; }
double TelemetrySnapshotModel::tripDistanceMiles() const { return tripDistanceMiles_; }
double TelemetrySnapshotModel::tripDurationMinutes() const { return tripDurationMinutes_; }
qint64 TelemetrySnapshotModel::timestampMs() const { return timestampMs_; }

void TelemetrySnapshotModel::refreshNow() { loadSnapshot(); }

QString TelemetrySnapshotModel::normalizeSourceName(const QString &rawSource) {
  QString normalized = rawSource;
  normalized.remove(QStringLiteral("SOURCE_TYPE_"));
  return normalized.toLower();
}

void TelemetrySnapshotModel::loadSnapshot() {
  QFile file(snapshotPath_);
  if (!file.exists() || !file.open(QIODevice::ReadOnly)) {
    return;
  }

  const QByteArray payload = file.readAll();
  file.close();

  const QJsonDocument doc = QJsonDocument::fromJson(payload);
  if (!doc.isObject()) {
    return;
  }

  const QJsonObject root = doc.object();

  const QJsonObject speedObj = root.value(QStringLiteral("vehicle_speed_mps")).toObject();
  const double nextSpeedMph =
      speedObj.value(QStringLiteral("value")).toDouble(0.0) * kMpsToMph;
  const double nextSpeedConfidence =
      speedObj.value(QStringLiteral("confidence")).toDouble(0.0);
  const QJsonObject rpmObj = root.value(QStringLiteral("engine_rpm")).toObject();
  const double nextEngineRpm = rpmObj.value(QStringLiteral("value")).toDouble(0.0);
  const double nextEngineRpmConfidence =
      rpmObj.value(QStringLiteral("confidence")).toDouble(0.0);
  const QJsonObject coolantObj = root.value(QStringLiteral("coolant_temp_c")).toObject();
  const double nextCoolantTempC = coolantObj.value(QStringLiteral("value")).toDouble(0.0);
  const double nextCoolantTempConfidence =
      coolantObj.value(QStringLiteral("confidence")).toDouble(0.0);
  const QJsonObject batteryObj = root.value(QStringLiteral("battery_voltage_v")).toObject();
  const double nextBatteryVoltageV = batteryObj.value(QStringLiteral("value")).toDouble(0.0);
  const double nextBatteryVoltageConfidence =
      batteryObj.value(QStringLiteral("confidence")).toDouble(0.0);
  const QJsonObject fuelObj = root.value(QStringLiteral("fuel_level_pct")).toObject();
  const double nextFuelLevelPct = fuelObj.value(QStringLiteral("value")).toDouble(0.0);
  const double nextFuelLevelConfidence =
      fuelObj.value(QStringLiteral("confidence")).toDouble(0.0);
  const QJsonObject obdObj = root.value(QStringLiteral("obd")).toObject();
  const bool nextObdConnected = obdObj.value(QStringLiteral("connected")).toBool(false);
  const QString nextObdLinkState =
      obdObj.value(QStringLiteral("link_state")).toString(QStringLiteral("disabled"));
  const double nextObdLastPollLatencyMs =
      obdObj.value(QStringLiteral("last_poll_latency_ms")).toDouble(0.0);
  const int nextObdSpeedPidAgeMs =
      static_cast<int>(obdObj.value(QStringLiteral("pid_speed_age_ms")).toDouble(-1.0));
  const int nextObdRpmPidAgeMs =
      static_cast<int>(obdObj.value(QStringLiteral("pid_rpm_age_ms")).toDouble(-1.0));

  const QJsonArray sourcesArray = root.value(QStringLiteral("sources_active")).toArray();
  QStringList sources;
  sources.reserve(sourcesArray.size());
  for (const QJsonValue &source : sourcesArray) {
    sources.push_back(normalizeSourceName(source.toString()));
  }
  const QString nextSourceSummary = sources.isEmpty() ? QStringLiteral("none") : sources.join(", ");

  const QJsonObject tripObj = root.value(QStringLiteral("trip")).toObject();
  const bool nextTripActive = tripObj.value(QStringLiteral("active")).toBool(false);
  const double nextTripDistanceMiles =
      tripObj.value(QStringLiteral("distance_m")).toDouble(0.0) * kMetersToMiles;
  const double nextTripDurationMinutes =
      tripObj.value(QStringLiteral("duration_s")).toDouble(0.0) / 60.0;

  const qint64 nextTimestampMs =
      static_cast<qint64>(root.value(QStringLiteral("timestamp_ms")).toDouble(0.0));

  if (speedMph_ == nextSpeedMph && speedConfidence_ == nextSpeedConfidence &&
      engineRpm_ == nextEngineRpm &&
      engineRpmConfidence_ == nextEngineRpmConfidence &&
      coolantTempC_ == nextCoolantTempC &&
      coolantTempConfidence_ == nextCoolantTempConfidence &&
      batteryVoltageV_ == nextBatteryVoltageV &&
      batteryVoltageConfidence_ == nextBatteryVoltageConfidence &&
      fuelLevelPct_ == nextFuelLevelPct &&
      fuelLevelConfidence_ == nextFuelLevelConfidence &&
      obdConnected_ == nextObdConnected &&
      obdLinkState_ == nextObdLinkState &&
      obdLastPollLatencyMs_ == nextObdLastPollLatencyMs &&
      obdSpeedPidAgeMs_ == nextObdSpeedPidAgeMs &&
      obdRpmPidAgeMs_ == nextObdRpmPidAgeMs &&
      sourceSummary_ == nextSourceSummary && tripActive_ == nextTripActive &&
      tripDistanceMiles_ == nextTripDistanceMiles &&
      tripDurationMinutes_ == nextTripDurationMinutes && timestampMs_ == nextTimestampMs) {
    return;
  }

  speedMph_ = nextSpeedMph;
  speedConfidence_ = nextSpeedConfidence;
  engineRpm_ = nextEngineRpm;
  engineRpmConfidence_ = nextEngineRpmConfidence;
  coolantTempC_ = nextCoolantTempC;
  coolantTempConfidence_ = nextCoolantTempConfidence;
  batteryVoltageV_ = nextBatteryVoltageV;
  batteryVoltageConfidence_ = nextBatteryVoltageConfidence;
  fuelLevelPct_ = nextFuelLevelPct;
  fuelLevelConfidence_ = nextFuelLevelConfidence;
  obdConnected_ = nextObdConnected;
  obdLinkState_ = nextObdLinkState;
  obdLastPollLatencyMs_ = nextObdLastPollLatencyMs;
  obdSpeedPidAgeMs_ = nextObdSpeedPidAgeMs;
  obdRpmPidAgeMs_ = nextObdRpmPidAgeMs;
  sourceSummary_ = nextSourceSummary;
  tripActive_ = nextTripActive;
  tripDistanceMiles_ = nextTripDistanceMiles;
  tripDurationMinutes_ = nextTripDurationMinutes;
  timestampMs_ = nextTimestampMs;
  emit snapshotChanged();
}
