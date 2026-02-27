#include "servicehealthmodel.h"

#include <QFile>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>

ServiceHealthModel::ServiceHealthModel(QObject *parent) : QAbstractListModel(parent) {
  snapshotPath_ = QStringLiteral("/run/retrocar/health_snapshot.json");

  timer_.setInterval(1000);
  connect(&timer_, &QTimer::timeout, this, &ServiceHealthModel::loadSnapshot);
  timer_.start();

  loadSnapshot();
}

int ServiceHealthModel::rowCount(const QModelIndex &parent) const {
  if (parent.isValid()) {
    return 0;
  }
  return items_.size();
}

QVariant ServiceHealthModel::data(const QModelIndex &index, int role) const {
  if (!index.isValid() || index.row() < 0 || index.row() >= items_.size()) {
    return {};
  }

  const Item &item = items_.at(index.row());
  switch (role) {
    case ServiceNameRole:
      return item.serviceName;
    case StatusRole:
      return item.status;
    case DetailsRole:
      return item.details;
    case AgeMsRole:
      return item.ageMs;
    default:
      return {};
  }
}

QHash<int, QByteArray> ServiceHealthModel::roleNames() const {
  return {
      {ServiceNameRole, "serviceName"},
      {StatusRole, "status"},
      {DetailsRole, "details"},
      {AgeMsRole, "ageMs"},
  };
}

QString ServiceHealthModel::snapshotPath() const { return snapshotPath_; }

void ServiceHealthModel::setSnapshotPath(const QString &path) {
  if (snapshotPath_ == path) {
    return;
  }
  snapshotPath_ = path;
  emit snapshotPathChanged();
  loadSnapshot();
}

void ServiceHealthModel::refreshNow() { loadSnapshot(); }

void ServiceHealthModel::loadSnapshot() {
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
  const QJsonArray services = root.value(QStringLiteral("services")).toArray();

  QList<Item> nextItems;
  nextItems.reserve(services.size());

  for (const QJsonValue &value : services) {
    if (!value.isObject()) {
      continue;
    }
    const QJsonObject obj = value.toObject();

    Item item;
    item.serviceName = obj.value(QStringLiteral("service_name")).toString();
    item.status = obj.value(QStringLiteral("status")).toString();
    item.ageMs = obj.value(QStringLiteral("age_ms")).toInteger(-1);

    const QJsonArray detailsArray = obj.value(QStringLiteral("details")).toArray();
    QStringList details;
    details.reserve(detailsArray.size());
    for (const QJsonValue &detail : detailsArray) {
      details.push_back(detail.toString());
    }
    item.details = details.join(QStringLiteral("; "));

    nextItems.push_back(item);
  }

  beginResetModel();
  items_ = nextItems;
  endResetModel();
}
