#include "storagesnapshotmodel.h"

#include <QFile>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>

namespace {
constexpr double kMetersToMiles = 0.00062137119223733;
}

StorageSnapshotModel::StorageSnapshotModel(QObject *parent) : QObject(parent) {
  snapshotPath_ = QStringLiteral("/run/retrocar/storage_snapshot.json");

  timer_.setInterval(1000);
  connect(&timer_, &QTimer::timeout, this, &StorageSnapshotModel::loadSnapshot);
  timer_.start();

  loadSnapshot();
}

QString StorageSnapshotModel::snapshotPath() const { return snapshotPath_; }

void StorageSnapshotModel::setSnapshotPath(const QString &path) {
  if (snapshotPath_ == path) {
    return;
  }
  snapshotPath_ = path;
  emit snapshotPathChanged();
  loadSnapshot();
}

int StorageSnapshotModel::telemetrySamples() const { return telemetrySamples_; }
int StorageSnapshotModel::alerts() const { return alerts_; }
int StorageSnapshotModel::trips() const { return trips_; }
int StorageSnapshotModel::activeTrips() const { return activeTrips_; }
QString StorageSnapshotModel::lastAlertCode() const { return lastAlertCode_; }
QString StorageSnapshotModel::lastAlertMessage() const { return lastAlertMessage_; }
QString StorageSnapshotModel::lastTripId() const { return lastTripId_; }
double StorageSnapshotModel::lastTripDistanceMiles() const { return lastTripDistanceMiles_; }
bool StorageSnapshotModel::lastTripActive() const { return lastTripActive_; }
QStringList StorageSnapshotModel::recentAlertLines() const { return recentAlertLines_; }
QStringList StorageSnapshotModel::recentTripLines() const { return recentTripLines_; }
int StorageSnapshotModel::telemetryRetentionDays() const { return telemetryRetentionDays_; }
int StorageSnapshotModel::tripRetentionDays() const { return tripRetentionDays_; }
int StorageSnapshotModel::alertRetentionDays() const { return alertRetentionDays_; }
qint64 StorageSnapshotModel::timestampMs() const { return timestampMs_; }

void StorageSnapshotModel::refreshNow() { loadSnapshot(); }

void StorageSnapshotModel::loadSnapshot() {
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
  const QJsonObject counts = root.value(QStringLiteral("counts")).toObject();
  const QJsonObject latestAlert = root.value(QStringLiteral("latest_alert")).toObject();
  const QJsonObject latestTrip = root.value(QStringLiteral("latest_trip")).toObject();
  const QJsonObject retentionPolicy = root.value(QStringLiteral("retention_policy")).toObject();
  const QJsonArray recentAlerts = root.value(QStringLiteral("recent_alerts")).toArray();
  const QJsonArray recentTrips = root.value(QStringLiteral("recent_trips")).toArray();

  const int nextTelemetrySamples = counts.value(QStringLiteral("telemetry_samples")).toInt(0);
  const int nextAlerts = counts.value(QStringLiteral("alerts")).toInt(0);
  const int nextTrips = counts.value(QStringLiteral("trips")).toInt(0);
  const int nextActiveTrips = counts.value(QStringLiteral("active_trips")).toInt(0);
  const QString nextLastAlertCode = latestAlert.value(QStringLiteral("code")).toString("none");
  const QString nextLastAlertMessage = latestAlert.value(QStringLiteral("message")).toString();
  const QString nextLastTripId = latestTrip.value(QStringLiteral("id")).toString("none");
  const double nextLastTripDistanceMiles =
      latestTrip.value(QStringLiteral("distance_m")).toDouble(0.0) * kMetersToMiles;
  const bool nextLastTripActive = latestTrip.value(QStringLiteral("active")).toBool(false);
  const int nextTelemetryRetentionDays =
      retentionPolicy.value(QStringLiteral("telemetry_retention_s")).toInt(0) / 86400;
  const int nextTripRetentionDays =
      retentionPolicy.value(QStringLiteral("trip_retention_s")).toInt(0) / 86400;
  const int nextAlertRetentionDays =
      retentionPolicy.value(QStringLiteral("alert_retention_s")).toInt(0) / 86400;
  QStringList nextRecentAlertLines;
  nextRecentAlertLines.reserve(recentAlerts.size());
  for (const QJsonValue &entryValue : recentAlerts) {
    const QJsonObject entry = entryValue.toObject();
    const QString code = entry.value(QStringLiteral("code")).toString("UNKNOWN");
    const QString message = entry.value(QStringLiteral("message")).toString();
    if (message.isEmpty()) {
      nextRecentAlertLines.append(code);
    } else {
      nextRecentAlertLines.append(QStringLiteral("%1: %2").arg(code, message));
    }
  }
  QStringList nextRecentTripLines;
  nextRecentTripLines.reserve(recentTrips.size());
  for (const QJsonValue &entryValue : recentTrips) {
    const QJsonObject entry = entryValue.toObject();
    const QString tripId = entry.value(QStringLiteral("id")).toString("trip");
    const double distanceMiles =
        entry.value(QStringLiteral("distance_m")).toDouble(0.0) * kMetersToMiles;
    const bool active = entry.value(QStringLiteral("active")).toBool(false);
    nextRecentTripLines.append(
        QStringLiteral("%1 - %2 mi - %3")
            .arg(tripId)
            .arg(distanceMiles, 0, 'f', 2)
            .arg(active ? QStringLiteral("active") : QStringLiteral("closed")));
  }
  const qint64 nextTimestampMs =
      static_cast<qint64>(root.value(QStringLiteral("timestamp_ms")).toDouble(0.0));

  if (telemetrySamples_ == nextTelemetrySamples && alerts_ == nextAlerts &&
      trips_ == nextTrips && activeTrips_ == nextActiveTrips &&
      lastAlertCode_ == nextLastAlertCode && lastAlertMessage_ == nextLastAlertMessage &&
      lastTripId_ == nextLastTripId &&
      lastTripDistanceMiles_ == nextLastTripDistanceMiles &&
      lastTripActive_ == nextLastTripActive &&
      telemetryRetentionDays_ == nextTelemetryRetentionDays &&
      tripRetentionDays_ == nextTripRetentionDays &&
      alertRetentionDays_ == nextAlertRetentionDays &&
      recentAlertLines_ == nextRecentAlertLines &&
      recentTripLines_ == nextRecentTripLines && timestampMs_ == nextTimestampMs) {
    return;
  }

  telemetrySamples_ = nextTelemetrySamples;
  alerts_ = nextAlerts;
  trips_ = nextTrips;
  activeTrips_ = nextActiveTrips;
  lastAlertCode_ = nextLastAlertCode;
  lastAlertMessage_ = nextLastAlertMessage;
  lastTripId_ = nextLastTripId;
  lastTripDistanceMiles_ = nextLastTripDistanceMiles;
  lastTripActive_ = nextLastTripActive;
  telemetryRetentionDays_ = nextTelemetryRetentionDays;
  tripRetentionDays_ = nextTripRetentionDays;
  alertRetentionDays_ = nextAlertRetentionDays;
  recentAlertLines_ = nextRecentAlertLines;
  recentTripLines_ = nextRecentTripLines;
  timestampMs_ = nextTimestampMs;
  emit snapshotChanged();
}
