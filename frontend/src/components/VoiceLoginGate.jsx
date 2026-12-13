import { useState } from 'react';
import { api } from '../api';

function normalizePhrase(value) {
  return value.toLocaleLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim().replace(/\s+/g, ' ');
}

function playUnlockBeep() {
  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  if (!AudioContextClass) return;
  const audioContext = new AudioContextClass();
  const oscillator = audioContext.createOscillator();
  const gain = audioContext.createGain();
  oscillator.type = 'sine';
  oscillator.frequency.setValueAtTime(880, audioContext.currentTime);
  gain.gain.setValueAtTime(0.0001, audioContext.currentTime);
  gain.gain.exponentialRampToValueAtTime(0.12, audioContext.currentTime + 0.02);
  gain.gain.exponentialRampToValueAtTime(0.0001, audioContext.currentTime + 0.2);
  oscillator.connect(gain);
  gain.connect(audioContext.destination);
  oscillator.start();
  oscillator.stop(audioContext.currentTime + 0.22);
  oscillator.onended = () => audioContext.close();
}

function VoiceLoginGate({ children, username, onUsernameChange, label = 'admin login' }) {
  const [unlocked, setUnlocked] = useState(false);
  const [needsPhrase, setNeedsPhrase] = useState(false);
  const [listening, setListening] = useState(false);
  const [message, setMessage] = useState('');

  const checkStatus = async () => {
    if (!username.trim()) {
      setMessage('Enter your admin username first.');
      return;
    }
    setListening(true);
    setMessage('Checking admin voice setup…');
    try {
      const result = await api('/auth/admin-voice-check/', {
        method: 'POST',
        authenticated: false,
        body: { username: username.trim(), phrase: '' },
      });
      if (result.configured) {
        setNeedsPhrase(true);
        setMessage('Voice phrase is registered. Say it to unlock the password form.');
      } else {
        setUnlocked(true);
        setMessage('No voice phrase is registered yet. Sign in with your password, then register one.');
      }
    } catch (error) {
      setMessage(error.message || 'Could not check voice setup. Please try again.');
    } finally {
      setListening(false);
    }
  };

  const listen = () => {
    if (!username.trim()) {
      setMessage('Enter your admin username first.');
      return;
    }
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Recognition) {
      setMessage('Voice input is not supported in this browser. Please use the latest Chrome browser.');
      return;
    }
    const recognition = new Recognition();
    recognition.lang = navigator.language || 'en-IN';
    recognition.continuous = false;
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;
    setMessage('Listening… speak your registered phrase clearly.');
    setListening(true);
    recognition.onresult = async (event) => {
      const phrase = normalizePhrase(event.results?.[0]?.[0]?.transcript || '');
      if (!phrase) {
        setMessage('I could not hear the phrase. Please try again.');
        setListening(false);
        return;
      }
      try {
        const result = await api('/auth/admin-voice-check/', {
          method: 'POST',
          authenticated: false,
          body: { username: username.trim(), phrase },
        });
        if (result.configured && result.matched) {
          playUnlockBeep();
          setUnlocked(true);
          setMessage('Phrase accepted. Beep! Your password form is unlocked.');
        } else {
          setMessage(result.configured
            ? 'That phrase did not match. Please try again.'
            : 'No voice phrase is registered. Sign in with your password first.');
        }
      } catch (error) {
        setMessage(error.message || 'Could not check the phrase. Please try again.');
      } finally {
        setListening(false);
      }
    };
    recognition.onerror = (event) => {
      setMessage(event.error === 'not-allowed'
        ? 'Allow microphone access in your browser, then try again.'
        : 'Voice recognition failed. Please try again.');
      setListening(false);
    };
    recognition.onend = () => setListening(false);
    try {
      recognition.start();
    } catch {
      setListening(false);
      setMessage('Voice recognition is already active. Please wait and try again.');
    }
  };

  if (unlocked) {
    return <div className="voice-gate-open">
      {message && <p className="voice-gate-message" role="status">{message}</p>}
      {children}
      <button className="text-button voice-lock-button" type="button" onClick={() => { setUnlocked(false); setNeedsPhrase(false); setMessage(''); }}>
        Lock {label} form
      </button>
    </div>;
  }

  return <section className="voice-gate" aria-label="Voice phrase access">
    <p className="voice-gate-eyebrow">VOICE ACCESS</p>
    <h3>{needsPhrase ? 'Speak your registered phrase' : 'Admin voice login'}</h3>
    <p className="voice-gate-copy">{needsPhrase
      ? `Say your phrase to unlock the ${label} form. You will still sign in with your password.`
      : 'Enter your admin username and continue. If a voice phrase is set, you will be asked to speak it; otherwise you can use password login.'}</p>
    <label className="voice-username-field">Admin username<input autoComplete="username" value={username} onChange={onUsernameChange} /></label>
    {needsPhrase ? (
      <button className="primary-button" type="button" disabled={listening} onClick={listen}>
        {listening ? 'Listening…' : 'Speak to unlock'}
      </button>
    ) : (
      <button className="primary-button" type="button" disabled={listening} onClick={checkStatus}>
        {listening ? 'Checking…' : 'Continue'}
      </button>
    )}
    {message && <p className="voice-gate-message" role="status">{message}</p>}
    <p className="voice-gate-note">This verifies the recognized words, not the speaker’s identity. Password is still required.</p>
  </section>;
}

export { normalizePhrase };
export default VoiceLoginGate;
