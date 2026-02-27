#pragma once

#include <QJsonObject>
#include <QObject>
#include <QProcess>
#include <QString>

class HeadlightControlModel final : public QObject {
  Q_OBJECT
  Q_PROPERTY(QString grpcSocket READ grpcSocket WRITE setGrpcSocket NOTIFY grpcSocketChanged)
  Q_PROPERTY(QString pythonExecutable READ pythonExecutable WRITE setPythonExecutable NOTIFY pythonExecutableChanged)
  Q_PROPERTY(QString commandScriptPath READ commandScriptPath WRITE setCommandScriptPath NOTIFY commandScriptPathChanged)
  Q_PROPERTY(bool commandInFlight READ commandInFlight NOTIFY statusChanged)
  Q_PROPERTY(bool lastCommandOk READ lastCommandOk NOTIFY statusChanged)
  Q_PROPERTY(QString lastResultText READ lastResultText NOTIFY statusChanged)
  Q_PROPERTY(QString state READ state NOTIFY statusChanged)
  Q_PROPERTY(bool oemOverrideActive READ oemOverrideActive NOTIFY statusChanged)
  Q_PROPERTY(bool faultActive READ faultActive NOTIFY statusChanged)
  Q_PROPERTY(QString faultCode READ faultCode NOTIFY statusChanged)
  Q_PROPERTY(qint64 lastUpdateMs READ lastUpdateMs NOTIFY statusChanged)

 public:
  explicit HeadlightControlModel(QObject *parent = nullptr);

  QString grpcSocket() const;
  void setGrpcSocket(const QString &socket);

  QString pythonExecutable() const;
  void setPythonExecutable(const QString &executable);

  QString commandScriptPath() const;
  void setCommandScriptPath(const QString &path);

  bool commandInFlight() const;
  bool lastCommandOk() const;
  QString lastResultText() const;
  QString state() const;
  bool oemOverrideActive() const;
  bool faultActive() const;
  QString faultCode() const;
  qint64 lastUpdateMs() const;

  Q_INVOKABLE void refreshStatus();
  Q_INVOKABLE void commandUp();
  Q_INVOKABLE void commandDown();
  Q_INVOKABLE void commandAuto();
  Q_INVOKABLE void commandFlash();
  Q_INVOKABLE void setOemOverride(bool enabled);

 signals:
  void grpcSocketChanged();
  void pythonExecutableChanged();
  void commandScriptPathChanged();
  void statusChanged();

 private:
  enum class PendingCommand {
    None,
    Status,
    Action,
  };

  static QString resolveDefaultScriptPath();
  void launchCommand(const QStringList &arguments, PendingCommand command);
  void handleCommandFinished(int exitCode, QProcess::ExitStatus exitStatus);
  void handleCommandError(QProcess::ProcessError error);
  bool updateFromPayload(const QJsonObject &payload);
  void sendAction(
      const QString &action,
      bool userInitiated,
      bool bypassAutomation,
      bool requireConfirm = false);

  QString grpcSocket_ = QStringLiteral("/run/retrocar/headlightd.grpc.sock");
  QString pythonExecutable_;
  QString commandScriptPath_;

  bool commandInFlight_ = false;
  bool lastCommandOk_ = true;
  QString lastResultText_ = QStringLiteral("idle");
  QString state_ = QStringLiteral("DOWN");
  bool oemOverrideActive_ = false;
  bool faultActive_ = false;
  QString faultCode_;
  qint64 lastUpdateMs_ = 0;

  PendingCommand pendingCommand_ = PendingCommand::None;
  QProcess process_;
};
