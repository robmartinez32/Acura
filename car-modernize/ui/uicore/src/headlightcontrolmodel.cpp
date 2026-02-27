#include "headlightcontrolmodel.h"

#include <QCoreApplication>
#include <QDir>
#include <QFileInfo>
#include <QJsonDocument>
#include <QProcess>

HeadlightControlModel::HeadlightControlModel(QObject *parent) : QObject(parent) {
  pythonExecutable_ = QString::fromUtf8(qgetenv("RETROCAR_PYTHON_BIN"));
  if (pythonExecutable_.isEmpty()) {
    pythonExecutable_ = QStringLiteral("python3");
  }

  commandScriptPath_ = QString::fromUtf8(qgetenv("RETROCAR_HEADLIGHT_CTL_PATH"));
  if (commandScriptPath_.isEmpty()) {
    commandScriptPath_ = resolveDefaultScriptPath();
  }

  connect(
      &process_,
      static_cast<void (QProcess::*)(int, QProcess::ExitStatus)>(&QProcess::finished),
      this,
      &HeadlightControlModel::handleCommandFinished);
  connect(
      &process_,
      &QProcess::errorOccurred,
      this,
      &HeadlightControlModel::handleCommandError);
}

QString HeadlightControlModel::grpcSocket() const { return grpcSocket_; }

void HeadlightControlModel::setGrpcSocket(const QString &socket) {
  if (grpcSocket_ == socket) {
    return;
  }
  grpcSocket_ = socket;
  emit grpcSocketChanged();
}

QString HeadlightControlModel::pythonExecutable() const { return pythonExecutable_; }

void HeadlightControlModel::setPythonExecutable(const QString &executable) {
  if (pythonExecutable_ == executable) {
    return;
  }
  pythonExecutable_ = executable;
  emit pythonExecutableChanged();
}

QString HeadlightControlModel::commandScriptPath() const { return commandScriptPath_; }

void HeadlightControlModel::setCommandScriptPath(const QString &path) {
  if (commandScriptPath_ == path) {
    return;
  }
  commandScriptPath_ = path;
  emit commandScriptPathChanged();
}

bool HeadlightControlModel::commandInFlight() const { return commandInFlight_; }
bool HeadlightControlModel::lastCommandOk() const { return lastCommandOk_; }
QString HeadlightControlModel::lastResultText() const { return lastResultText_; }
QString HeadlightControlModel::state() const { return state_; }
bool HeadlightControlModel::oemOverrideActive() const { return oemOverrideActive_; }
bool HeadlightControlModel::faultActive() const { return faultActive_; }
QString HeadlightControlModel::faultCode() const { return faultCode_; }
qint64 HeadlightControlModel::lastUpdateMs() const { return lastUpdateMs_; }

void HeadlightControlModel::refreshStatus() {
  launchCommand(
      {
          commandScriptPath_,
          QStringLiteral("--socket"),
          grpcSocket_,
          QStringLiteral("status"),
      },
      PendingCommand::Status);
}

void HeadlightControlModel::commandUp() {
  sendAction(QStringLiteral("up"), true, false);
}

void HeadlightControlModel::commandDown() {
  sendAction(QStringLiteral("down"), true, false);
}

void HeadlightControlModel::commandAuto() {
  sendAction(QStringLiteral("auto"), true, false);
}

void HeadlightControlModel::commandFlash() {
  sendAction(QStringLiteral("flash"), true, false);
}

void HeadlightControlModel::setOemOverride(bool enabled) {
  if (enabled) {
    sendAction(
        QStringLiteral("unspecified"),
        false,
        true);
    return;
  }
  sendAction(QStringLiteral("down"), true, false);
}

QString HeadlightControlModel::resolveDefaultScriptPath() {
  const QString envRoot = QString::fromUtf8(qgetenv("RETROCAR_ROOT"));
  const QString appDir = QCoreApplication::applicationDirPath();
  const QString cwd = QDir::currentPath();

  const QStringList candidates = {
      envRoot.isEmpty() ? QString() : QDir(envRoot).filePath(QStringLiteral("scripts/headlight_ctl.py")),
      QDir(cwd).filePath(QStringLiteral("scripts/headlight_ctl.py")),
      QDir(cwd).filePath(QStringLiteral("car-modernize/scripts/headlight_ctl.py")),
      QDir(appDir).filePath(QStringLiteral("../scripts/headlight_ctl.py")),
      QDir(appDir).filePath(QStringLiteral("../../scripts/headlight_ctl.py")),
      QStringLiteral("/opt/retrocar/current/scripts/headlight_ctl.py"),
      QStringLiteral("/opt/retrocar/scripts/headlight_ctl.py"),
  };

  for (const QString &candidate : candidates) {
    if (candidate.isEmpty()) {
      continue;
    }
    if (QFileInfo::exists(candidate)) {
      return candidate;
    }
  }
  return QStringLiteral("scripts/headlight_ctl.py");
}

void HeadlightControlModel::launchCommand(const QStringList &arguments, PendingCommand command) {
  if (commandInFlight_) {
    lastCommandOk_ = false;
    lastResultText_ = QStringLiteral("headlight command already in flight");
    emit statusChanged();
    return;
  }
  if (pythonExecutable_.trimmed().isEmpty()) {
    lastCommandOk_ = false;
    lastResultText_ = QStringLiteral("python executable is not configured");
    emit statusChanged();
    return;
  }
  const QString scriptPath = arguments.empty() ? QString() : arguments.at(0);
  if (scriptPath.isEmpty() || !QFileInfo::exists(scriptPath)) {
    lastCommandOk_ = false;
    lastResultText_ = QStringLiteral("headlight command script missing");
    emit statusChanged();
    return;
  }

  pendingCommand_ = command;
  commandInFlight_ = true;
  emit statusChanged();

  process_.setProgram(pythonExecutable_);
  process_.setArguments(arguments);
  process_.start();
}

void HeadlightControlModel::handleCommandFinished(int exitCode, QProcess::ExitStatus exitStatus) {
  commandInFlight_ = false;

  const QByteArray stdoutBytes = process_.readAllStandardOutput();
  const QByteArray stderrBytes = process_.readAllStandardError();

  QJsonParseError parseError {};
  const QJsonDocument doc = QJsonDocument::fromJson(stdoutBytes, &parseError);
  bool payloadHandled = false;
  if (doc.isObject()) {
    payloadHandled = updateFromPayload(doc.object());
  }

  if (!payloadHandled) {
    lastCommandOk_ = false;
    const QString parseIssue = parseError.error == QJsonParseError::NoError
                                   ? QStringLiteral("unknown_result")
                                   : parseError.errorString();
    lastResultText_ = QStringLiteral("headlight command parse failure: %1").arg(parseIssue);
  }

  if (exitStatus != QProcess::NormalExit || exitCode != 0) {
    lastCommandOk_ = false;
    const QString stderrText = QString::fromUtf8(stderrBytes).trimmed();
    if (!stderrText.isEmpty()) {
      lastResultText_ = stderrText;
    } else if (lastResultText_.isEmpty()) {
      lastResultText_ = QStringLiteral("headlight command failed");
    }
  }

  pendingCommand_ = PendingCommand::None;
  emit statusChanged();
}

void HeadlightControlModel::handleCommandError(QProcess::ProcessError error) {
  commandInFlight_ = false;
  pendingCommand_ = PendingCommand::None;
  lastCommandOk_ = false;
  lastResultText_ =
      QStringLiteral("headlight command process error: %1").arg(static_cast<int>(error));
  emit statusChanged();
}

bool HeadlightControlModel::updateFromPayload(const QJsonObject &payload) {
  const bool payloadOk = payload.value(QStringLiteral("ok")).toBool(false);
  if (!payloadOk) {
    lastCommandOk_ = false;
    lastResultText_ = payload.value(QStringLiteral("error")).toString(QStringLiteral("command failed"));
    return true;
  }

  state_ = payload.value(QStringLiteral("state")).toString(state_);
  oemOverrideActive_ = payload.value(QStringLiteral("oem_override_active")).toBool(false);
  faultActive_ = payload.value(QStringLiteral("fault_active")).toBool(false);
  faultCode_ = payload.value(QStringLiteral("fault_code")).toString();
  lastUpdateMs_ = static_cast<qint64>(payload.value(QStringLiteral("timestamp_ms")).toDouble(0.0));
  lastCommandOk_ = true;
  lastResultText_ = pendingCommand_ == PendingCommand::Status
                        ? QStringLiteral("status refreshed")
                        : QStringLiteral("command applied");
  return true;
}

void HeadlightControlModel::sendAction(
    const QString &action,
    bool userInitiated,
    bool bypassAutomation,
    bool requireConfirm) {
  launchCommand(
      {
          commandScriptPath_,
          QStringLiteral("--socket"),
          grpcSocket_,
          QStringLiteral("command"),
          QStringLiteral("--action"),
          action,
          QStringLiteral("--user-initiated"),
          userInitiated ? QStringLiteral("true") : QStringLiteral("false"),
          QStringLiteral("--bypass-automation"),
          bypassAutomation ? QStringLiteral("true") : QStringLiteral("false"),
          QStringLiteral("--require-confirm"),
          requireConfirm ? QStringLiteral("true") : QStringLiteral("false"),
      },
      PendingCommand::Action);
}
