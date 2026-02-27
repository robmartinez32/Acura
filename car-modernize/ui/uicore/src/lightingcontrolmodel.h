#pragma once

#include <QJsonObject>
#include <QObject>
#include <QProcess>
#include <QString>
#include <QTimer>

class LightingControlModel final : public QObject {
  Q_OBJECT
  Q_PROPERTY(QString grpcSocket READ grpcSocket WRITE setGrpcSocket NOTIFY grpcSocketChanged)
  Q_PROPERTY(QString pythonExecutable READ pythonExecutable WRITE setPythonExecutable NOTIFY pythonExecutableChanged)
  Q_PROPERTY(QString commandScriptPath READ commandScriptPath WRITE setCommandScriptPath NOTIFY commandScriptPathChanged)
  Q_PROPERTY(QString settingsPath READ settingsPath WRITE setSettingsPath NOTIFY settingsPathChanged)
  Q_PROPERTY(bool commandInFlight READ commandInFlight NOTIFY statusChanged)
  Q_PROPERTY(bool allowWhileDriving READ allowWhileDriving WRITE setAllowWhileDriving NOTIFY allowWhileDrivingChanged)
  Q_PROPERTY(bool unsafeOverrideUnlocked READ unsafeOverrideUnlocked WRITE setUnsafeOverrideUnlocked NOTIFY unsafeOverrideUnlockedChanged)
  Q_PROPERTY(bool unsafeModeEnabled READ unsafeModeEnabled NOTIFY statusChanged)
  Q_PROPERTY(bool lastCommandOk READ lastCommandOk NOTIFY statusChanged)
  Q_PROPERTY(QString lastResultText READ lastResultText NOTIFY statusChanged)
  Q_PROPERTY(QString currentMode READ currentMode NOTIFY statusChanged)
  Q_PROPERTY(double currentBrightnessPct READ currentBrightnessPct NOTIFY statusChanged)
  Q_PROPERTY(QString currentColorHex READ currentColorHex NOTIFY statusChanged)
  Q_PROPERTY(qint64 lastUpdateMs READ lastUpdateMs NOTIFY statusChanged)

 public:
  explicit LightingControlModel(QObject *parent = nullptr);

  QString grpcSocket() const;
  void setGrpcSocket(const QString &socket);

  QString pythonExecutable() const;
  void setPythonExecutable(const QString &executable);

  QString commandScriptPath() const;
  void setCommandScriptPath(const QString &path);

  QString settingsPath() const;
  void setSettingsPath(const QString &path);

  bool commandInFlight() const;

  bool allowWhileDriving() const;
  void setAllowWhileDriving(bool value);

  bool unsafeOverrideUnlocked() const;
  void setUnsafeOverrideUnlocked(bool value);

  bool unsafeModeEnabled() const;
  bool lastCommandOk() const;
  QString lastResultText() const;
  QString currentMode() const;
  double currentBrightnessPct() const;
  QString currentColorHex() const;
  qint64 lastUpdateMs() const;

  Q_INVOKABLE void refreshStatus();
  Q_INVOKABLE void applyMode(
      const QString &presetId,
      const QString &modeName,
      int red,
      int green,
      int blue,
      double brightnessPct);

 signals:
  void grpcSocketChanged();
  void pythonExecutableChanged();
  void commandScriptPathChanged();
  void settingsPathChanged();
  void allowWhileDrivingChanged();
  void unsafeOverrideUnlockedChanged();
  void statusChanged();

 private:
  enum class PendingCommand {
    None,
    GetStatus,
    SetMode,
  };

  static QString resolveDefaultScriptPath();
  static QString resolveDefaultSettingsPath();
  static bool isUnsafeMode(const QString &modeName);

  void launchCommand(const QStringList &arguments, PendingCommand command);
  void handleCommandFinished(int exitCode, QProcess::ExitStatus exitStatus);
  void handleCommandError(QProcess::ProcessError error);
  bool updateFromPayload(const QJsonObject &payload);
  void loadSettings();
  void persistSettings();

  QString grpcSocket_ = QStringLiteral("/run/retrocar/lightingd.grpc.sock");
  QString pythonExecutable_;
  QString commandScriptPath_;
  QString settingsPath_;

  bool commandInFlight_ = false;
  bool allowWhileDriving_ = false;
  bool unsafeOverrideUnlocked_ = false;
  bool unsafeModeEnabled_ = false;
  bool lastCommandOk_ = true;
  QString lastResultText_ = QStringLiteral("idle");
  QString currentMode_ = QStringLiteral("LIGHTING_MODE_OFF");
  double currentBrightnessPct_ = 0.0;
  int currentRed_ = 0;
  int currentGreen_ = 0;
  int currentBlue_ = 0;
  qint64 lastUpdateMs_ = 0;

  PendingCommand pendingCommand_ = PendingCommand::None;
  QProcess process_;
};
