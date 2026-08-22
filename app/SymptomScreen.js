import { Audio } from 'expo-av';

async function recordAndSubmit(userId, API_BASE) {
  const { status } = await Audio.requestPermissionsAsync();
  if (status !== 'granted') {
    alert('Microphone permission is required.');
    return;
  }

  await Audio.setAudioModeAsync({ allowsRecordingIOS: true, playsInSilentModeIOS: true });

  const recording = new Audio.Recording();
  await recording.prepareToRecordAsync(Audio.RecordingOptionsPresets.HIGH_QUALITY);
  await recording.startAsync();

  // Stop after 5 seconds for this simple version (swap for a stop button later)
  await new Promise((resolve) => setTimeout(resolve, 5000));
  await recording.stopAndUnloadAsync();
  const uri = recording.getURI();

  const formData = new FormData();
  formData.append('audio', {
    uri,
    name: 'symptom.wav',
    type: 'audio/wav',
  });

  const res = await fetch(`${API_BASE}/voice-symptom?user_id=${userId}`, {
    method: 'POST',
    body: formData,
    headers: { 'Content-Type': 'multipart/form-data' },
  });

  return res.json();
}