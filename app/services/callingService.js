// app/services/callingService.js
// Agora RTC wrapper for in-app emergency audio/video calls with seamless audio <-> video toggle.
// Dynamically loads `react-native-agora` when running inside an Expo Development Build (EAS/local).
// Degrades gracefully in Expo Go without crashing so escalation & UI flows remain testable.

let AgoraModule = null;
let agoraEngine = null;

try {
  AgoraModule = require("react-native-agora");
} catch (e) {
  AgoraModule = null;
}

export function isNativeAgoraAvailable() {
  return Boolean(AgoraModule && typeof AgoraModule.createAgoraRtcEngine === "function");
}

export function getAgoraComponents() {
  if (!AgoraModule) return { RtcSurfaceView: null };
  return {
    RtcSurfaceView: AgoraModule.RtcSurfaceView || null,
  };
}

export async function joinEmergencyChannel({
  appId,
  token,
  channelName,
  uid,
  enableVideo = false,
  onRemoteUserJoined,
  onRemoteUserLeft,
  onError,
}) {
  if (!isNativeAgoraAvailable()) {
    return {
      connected: false,
      nativeRequired: true,
      message:
        "Agora native SDK is not bundled in Expo Go. Build an Expo Development Build with `react-native-agora` for live audio/video media.",
    };
  }

  if (!appId || !channelName) {
    return { connected: false, message: "Missing Agora App ID or channel name." };
  }

  try {
    if (!agoraEngine) {
      agoraEngine = AgoraModule.createAgoraRtcEngine();
      agoraEngine.initialize({
        appId,
        channelProfile: AgoraModule.ChannelProfileType?.ChannelProfileCommunication ?? 0,
      });
    }

    agoraEngine.registerEventHandler({
      onJoinChannelSuccess: () => {},
      onUserJoined: (_connection, remoteUid) => {
        if (onRemoteUserJoined) onRemoteUserJoined(remoteUid);
      },
      onUserOffline: (_connection, remoteUid) => {
        if (onRemoteUserLeft) onRemoteUserLeft(remoteUid);
      },
      onError: (errCode, msg) => {
        if (onError) onError(errCode, msg);
      },
    });

    agoraEngine.enableAudio();
    if (enableVideo) {
      agoraEngine.enableVideo();
      agoraEngine.startPreview?.();
    } else {
      agoraEngine.disableVideo?.();
    }

    agoraEngine.joinChannel(token || "", channelName, Number(uid) || 0, {
      clientRoleType: AgoraModule.ClientRoleType?.ClientRoleBroadcaster ?? 1,
    });

    return { connected: true, nativeRequired: false };
  } catch (err) {
    return { connected: false, message: err.message || "Failed to join Agora channel." };
  }
}

export function setMicrophoneMuted(muted) {
  try {
    agoraEngine?.muteLocalAudioStream?.(Boolean(muted));
  } catch (e) {}
}

export function setSpeakerphoneEnabled(enabled) {
  try {
    agoraEngine?.setEnableSpeakerphone?.(Boolean(enabled));
  } catch (e) {}
}

export function setVideoEnabled(enabled) {
  try {
    if (enabled) {
      agoraEngine?.enableVideo?.();
      agoraEngine?.enableLocalVideo?.(true);
      agoraEngine?.startPreview?.();
    } else {
      agoraEngine?.enableLocalVideo?.(false);
      agoraEngine?.disableVideo?.();
    }
  } catch (e) {}
}

export function leaveEmergencyChannel() {
  try {
    agoraEngine?.stopPreview?.();
    agoraEngine?.leaveChannel?.();
    agoraEngine?.release?.();
  } catch (e) {}
  agoraEngine = null;
}
