#pragma once

#include <QAbstractListModel>
#include <QList>
#include <QTimer>

class ServiceHealthModel final : public QAbstractListModel {
  Q_OBJECT
  Q_PROPERTY(QString snapshotPath READ snapshotPath WRITE setSnapshotPath NOTIFY snapshotPathChanged)

 public:
  enum Roles {
    ServiceNameRole = Qt::UserRole + 1,
    StatusRole,
    DetailsRole,
    AgeMsRole,
  };

  explicit ServiceHealthModel(QObject *parent = nullptr);

  int rowCount(const QModelIndex &parent = QModelIndex()) const override;
  QVariant data(const QModelIndex &index, int role) const override;
  QHash<int, QByteArray> roleNames() const override;

  QString snapshotPath() const;
  void setSnapshotPath(const QString &path);

  Q_INVOKABLE void refreshNow();

 signals:
  void snapshotPathChanged();

 private:
  struct Item {
    QString serviceName;
    QString status;
    QString details;
    qint64 ageMs = -1;
  };

  void loadSnapshot();

  QList<Item> items_;
  QString snapshotPath_;
  QTimer timer_;
};
