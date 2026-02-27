#include "lightingcontrolmodel.h"

#include <QCoreApplication>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonValue>
#include <QProcess>
#include <QSaveFile>

namespace {
constexpr double kBrightnessMin = 0.0;
constexpr double kBrightnessMax = 100.0;

QString clampBrightnessString(double brightnessPct) {
  const double clamped = qBound(kBrightnessMin, brightnessPct, kBrightnessMax);
  return QString::number(clamped / 100.0, 'f', 3);
}
}  // namespace

LightingControlModel::LightingControlModel(QObject *parent) : QObject(parent) {
  pythonExecutable_ = QString::fromUtf8(qgetenv("RETROCAR_PYTHON_BIN"));
  if (pythonExecutable_.isEmpty()) {
    pythonExecutable_ = QStringLiteral("python3");
  }

  commandScriptPath_ = QString::fromUtf8(qgetenv("RETROCAR_LIGHTING_CTL_PATH"));
  if (commandScriptPath_.isEmpty()) {
    commandScriptPath_ = resolveDefaultScriptPath();
  }

  settingsPath_ = QString::fromUtf8(qgetenv("RETROCAR_UI_LIGHTING_SETTINGS_PATH"));
  if (settingsPath_.isEmpty()) {
    settingsPath_ = resolveDefaultSettingsPath();
  }

  connect(
      &process_,
      static_cast<void (QProcess::*)(int, QProcess::ExitStatus)>(&QProcess::finished),
      this,
      &LightingControlModel::handleCommandFinished);
  connect(
      &process_,
      &QProcess::errorOccurred,
      this,
      &LightingControlModel::handleCommandError);

  loadSettings();
}

QString LightingControlModel::grpcSocket() const { return grpcSocket_; }

void LightingControlModel::setGrpcSocket(const QString &socket) {
  if (grpcSocket_ == socket) {
    return;
  }
  grpcSocket_ = socket;
  emit grpcSocketChanged();
}

QString LightingControlModel::pythonExecutable() const { return pythonExecutable_; }

void LightingControlModel::setPythonExecutable(const QString &executable) {
  if (pythonExecutable_ == executable) {
    return;
  }
  pythonExecutable_ = executable;
  emit pythonExecutableChanged();
}

QString LightingControlModel::commandScriptPath() const { return commandScriptPath_; }

void LightingControlModel::setCommandScriptPath(const QString &path) {
  if (commandScriptPath_ == path) {
    return;
  }
  commandScriptPath_ = path;
  emit commandScriptPathChanged();
}

QString LightingControlModel::settingsPath() const { return settingsPath_; }

void LightingControlModel::setSettingsPath(const QString &path) {
  if (settingsPath_ == path) {
    return;
  }
  settingsPath_ = path;
  emit settingsPathChanged();
  loadSettings();
}

bool LightingControlModel::commandInFlight() const { return commandInFlight_; }
bool LightingControlModel::allowWhileDriving() const { return allowWhileDriving_; }
bool LightingControlModel::unsafeOverrideUnlocked() const { return unsafeOverrideUnlocked_; }
bool LightingControlModel::unsafeModeEnabled() const { return unsafeModeEnabled_; }
bool LightingControlModel::lastCommandOk() const { return lastCommandOk_; }
QString LightingControlModel::lastResultText() const { return lastResultText_; }
QString LightingControlModel::currentMode() const { return currentMode_; }
double LightingControlModel::currentBrightnessPct() const { return currentBrightnessPct_; }
qint64 LightingControlModel::lastUpdateMs() const { return lastUpdateMs_; }

QString LightingControlModel::currentColorHex() const {
  return QStringLiteral("#%1%2%3")
      .arg(currentRed_, 2, 16, QChar('0'))
      .arg(currentGreen_, 2, 16, QChar('0'))
      .arg(currentBlue_, 2, 16, QChar('0'))
      .toUpper();
}

void LightingControlModel::setAllowWhileDriving(bool value) {
  if (allowWhileDriving_ == value) {
    return;
  }
  allowWhileDriving_ = value;
  persistSettings();
  emit allowWhileDrivingChanged();
  emit statusChanged();
}

void LightingControlModel::setUnsafeOverrideUnlocked(bool value) {
  if (unsafeOverrideUnlocked_ == value) {
    return;
  }
  unsafeOverrideUnlocked_ = value;
  if (!unsafeOverrideUnlocked_) {
    allowWhileDriving_ = false;
    emit allowWhileDrivingChanged();
  }
  persistSettings();
  emit unsafeOverrideUnlockedChanged();
  emit statusChanged();
}

void LightingControlModel::refreshStatus() {
  launchCommand(
      {
          commandScriptPath_,
          QStringLiteral("--socket"),
          grpcSocket_,
          QStringLiteral("get-status"),
      },
      PendingCommand::GetStatus);
}

void LightingControlModel::applyMode(
    const QString &presetId,
    const QString &modeName,
    int red,
    int green,
    int blue,
    double brightnessPct) {
  const QString normalizedMode = modeName.trimmed().toLower();
  if (isUnsafeMode(normalizedMode) && !unsafeOverrideUnlocked_) {
    lastCommandOk_ = false;
    lastResultText_ = QStringLiteral("unsafe mode requires override unlock");
    emit statusChanged();
    return;
  }

  const bool effectiveAllowWhileDriving = unsafeOverrideUnlocked_ && allowWhileDriving_;
  const int clampedRed = qBound(0, red, 255);
  const int clampedGreen = qBound(0, green, 255);
  const int clampedBlue = qBound(0, blue, 255);

  launchCommand(
      {
          commandScriptPath_,
          QStringLiteral("--socket"),
          grpcSocket_,
          QStringLiteral("set-mode"),
          QStringLiteral("--preset-id"),
          presetId,
          QStringLiteral("--mode"),
          normalizedMode,
          QStringLiteral("--r"),
          QString::number(clampedRed),
          QStringLiteral("--g"),
          QString::number(clampedGreen),
          QStringLiteral("--b"),
          QString::number(clampedBlue),
          QStringLiteral("--brightness"),
          clampBrightnessString(brightnessPct),
          QStringLiteral("--allow-while-driving"),
          effectiveAllowWhileDriving ? QStringLiteral("true") : QStringLiteral("false"),
      },
      PendingCommand::SetMode);
}

QString LightingControlModel::resolveDefaultScriptPath() {
  const QString envRoot = QString::fromUtf8(qgetenv("RETROCAR_ROOT"));
  const QString appDir = QCoreApplication::applicationDirPath();
  const QString cwd = QDir::currentPath();

  const QStringList candidates = {
      envRoot.isEmpty() ? QString() : QDir(envRoot).filePath(QStringLiteral("scripts/lighting_ctl.py")),
      QDir(cwd).filePath(QStringLiteral("scripts/lighting_ctl.py")),
      QDir(cwd).filePath(QStringLiteral("car-modernize/scripts/lighting_ctl.py")),
      QDir(appDir).filePath(QStringLiteral("../scripts/lighting_ctl.py")),
      QDir(appDir).filePath(QStringLiteral("../../scripts/lighting_ctl.py")),
      QStringLiteral("/opt/retrocar/current/scripts/lighting_ctl.py"),
      QStringLiteral("/opt/retrocar/scripts/lighting_ctl.py"),
  };

  for (const QString &candidate : candidates) {
    if (candidate.isEmpty()) {
      continue;
    }
    if (QFileInfo::exists(candidate)) {
      return candidate;
    }
  }
  return QStringLiteral("scripts/lighting_ctl.py");
}

QString LightingControlModel::resolveDefaultSettingsPath() {
  return QStringLiteral("/run/retrocar/ui_lighting_settings.json");
}

bool LightingControlModel::isUnsafeMode(const QString &modeName) {
  return modeName == QStringLiteral("rainbow") || modeName == QStringLiteral("music") ||
         modeName == QStringLiteral("music_reactive") ||
         modeName == QStringLiteral("music-reactive") ||
         modeName == QStringLiteral("breath");
}

void LightingControlModel::launchCommand(const QStringList &arguments, PendingCommand command) {
  if (commandInFlight_) {
    lastCommandOk_ = false;
    lastResultText_ = QStringLiteral("lighting command already in flight");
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
    lastResultText_ = QStringLiteral("lighting command script missing");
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

void LightingControlModel::handleCommandFinished(int exitCode, QProcess::ExitStatus exitStatus) {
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
    lastResultText_ = QStringLiteral("lighting command parse failure: %1")
                          .arg(parseIssue);
  }

  if (exitStatus != QProcess::NormalExit || exitCode != 0) {
    lastCommandOk_ = false;
    const QString stderrText = QString::fromUtf8(stderrBytes).trimmed();
    if (!stderrText.isEmpty()) {
      lastResultText_ = stderrText;
    } else if (lastResultText_.isEmpty()) {
      lastResultText_ = QStringLiteral("lighting command failed");
    }
  }

  pendingCommand_ = PendingCommand::None;
  emit statusChanged();
}

void LightingControlModel::handleCommandError(QProcess::ProcessError error) {
  commandInFlight_ = false;
  pendingCommand_ = PendingCommand::None;
  lastCommandOk_ = false;
  lastResultText_ = QStringLiteral("lighting command process error: %1").arg(static_cast<int>(error));
  emit statusChanged();
}

bool LightingControlModel::updateFromPayload(const QJsonObject &payload) {
  const bool payloadOk = payload.value(QStringLiteral("ok")).toBool(false);
  if (!payloadOk) {
    lastCommandOk_ = false;
    lastResultText_ = payload.value(QStringLiteral("error")).toString(QStringLiteral("command failed"));
    return true;
  }

  currentMode_ = payload.value(QStringLiteral("mode")).toString(currentMode_);
  currentBrightnessPct_ = payload.value(QStringLiteral("brightness")).toDouble(0.0) * 100.0;
  currentRed_ = qBound(0, payload.value(QStringLiteral("r")).toInt(0), 255);
  currentGreen_ = qBound(0, payload.value(QStringLiteral("g")).toInt(0), 255);
  currentBlue_ = qBound(0, payload.value(QStringLiteral("b")).toInt(0), 255);
  unsafeModeEnabled_ = payload.value(QStringLiteral("unsafe_mode_enabled")).toBool(false);
  lastUpdateMs_ = static_cast<qint64>(payload.value(QStringLiteral("timestamp_ms")).toDouble(0.0));
  lastCommandOk_ = true;
  if (pendingCommand_ == PendingCommand::GetStatus) {
    lastResultText_ = QStringLiteral("status refreshed");
  } else {
    lastResultText_ = QStringLiteral("command applied");
  }
  return true;
}

void LightingControlModel::loadSettings() {
  QFile file(settingsPath_);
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
  allowWhileDriving_ = root.value(QStringLiteral("allow_while_driving")).toBool(false);
  unsafeOverrideUnlocked_ = root.value(QStringLiteral("unsafe_override_unlocked")).toBool(false);
}

void LightingControlModel::persistSettings() {
  if (settingsPath_.trimmed().isEmpty()) {
    return;
  }

  QFileInfo info(settingsPath_);
  const QString dirPath = info.absolutePath();
  if (!dirPath.isEmpty()) {
    QDir().mkpath(dirPath);
  }

  QSaveFile file(settingsPath_);
  if (!file.open(QIODevice::WriteOnly)) {
    return;
  }

  const QJsonObject root = {
      {QStringLiteral("allow_while_driving"), QJsonValue(allowWhileDriving_)},
      {QStringLiteral("unsafe_override_unlocked"), QJsonValue(unsafeOverrideUnlocked_)},
  };
  file.write(QJsonDocument(root).toJson(QJsonDocument::Compact));
  file.commit();
}
