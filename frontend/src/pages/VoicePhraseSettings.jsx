import { useEffect, useState } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';
import { normalizePhrase } from '../components/VoiceLoginGate';

function VoicePhraseSettings() {
  const { navigate } = useApp();
  const [hasPhrase, setHasPhrase] = useState(false);
  const [firstPhrase, setFirstPhrase] = useState('');
  const [listening, setListening] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState(false);

  useEffect(() => {
    api('/admin/voice-phrase/')
      .then((result) => setHasPhrase(result.configured))
      .catch((requestError) => { setError(true); setMessage(requestError.message); });
  }, []);

  const capture = () => {
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Recognition) {
      setError(true);
      setMessage('Voice input is not supported in this browser. Please use the latest Chrome browser.');
      return;
    }
    if (!window.crypto?.subtle) {
      setError(true);
      setMessage('Voice phrase setup needs HTTPS or localhost.');
      return;
    }

    const recognition = new Recognition();
    recognition.lang = navigator.language || 'en-IN';
    recognition.continuous = false;
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;
    setListening(true);
    setError(false);
    setMessage('Listening… say your new phrase clearly.');
    recognition.onresult = async (event) => {
      const spoken = normalizePhrase(event.results?.[0]?.[0]?.transcript || '');
      if (!spoken) {
        setError(true);
        setMessage('I could not hear a phrase. Please try again.');
        setListening(false);
        return;
      }
      if (!firstPhrase) {
        setFirstPhrase(spoken);
        setMessage('Phrase recorded once. Say the same phrase again to confirm it.');
        setListening(false);
        return;
      }
      if (spoken !== firstPhrase) {
        setFirstPhrase('');
        setError(true);
        setMessage('The two phrases did not match. Start again and repeat the same phrase.');
        setListening(false);
        return;
      }
      try {
        await api('/admin/voice-phrase/', { method: 'POST', body: { phrase: spoken } });
        setHasPhrase(true);
        setFirstPhrase('');
        setError(false);
        setMessage('Voice phrase saved securely on the server. It will be required before the next admin login.');
      } catch (requestError) {
        setError(true);
        setMessage(requestError.message || 'Could not save the voice phrase. Please try again.');
      } finally {
        setListening(false);
      }
    };
    recognition.onerror = (event) => {
      setError(true);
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
      setError(true);
      setMessage('Voice recognition is already active. Please wait and try again.');
    }
  };

  const removePhrase = () => {
    api('/admin/voice-phrase/', { method: 'DELETE' })
      .then(() => {
        setHasPhrase(false);
        setFirstPhrase('');
        setError(false);
        setMessage('Voice phrase removed. Password login will be available next time.');
      })
      .catch((requestError) => { setError(true); setMessage(requestError.message); });
  };

  return <section className="voice-settings-page">
    <p className="eyebrow">ACCOUNT SECURITY</p>
    <h1>Voice phrase</h1>
    <p className="muted">Voice setup is optional and applies only to admin login. The phrase hash is saved on the server for your admin account; raw audio is not stored.</p>
    <div className="voice-settings-card">
      <span className={`voice-settings-status ${hasPhrase ? 'is-set' : ''}`}>{hasPhrase ? 'Phrase registered' : 'No phrase registered'}</span>
      <h2>{hasPhrase ? 'Change your phrase' : 'Register a phrase'}</h2>
      <p>Say a short phrase twice. After it is saved, say the same phrase on the admin login page; the password form will then open. You can change or remove the phrase here later.</p>
      <button className="primary-button" type="button" disabled={listening} onClick={capture}>
        {listening ? 'Listening…' : firstPhrase ? 'Confirm phrase' : hasPhrase ? 'Record new phrase' : 'Start voice registration'}
      </button>
      {message && <p className={error ? 'voice-settings-message is-error' : 'voice-settings-message'} role="status">{message}</p>}
      {hasPhrase && <button className="text-button voice-remove-button" type="button" onClick={removePhrase}>Remove voice phrase</button>}
      <p className="voice-gate-note">This checks the spoken words, not who is speaking. Password is still required. The server stores only a keyed phrase hash; it does not store your recording.</p>
    </div>
    <button className="outline-button" type="button" onClick={() => navigate('/dashboard')}>Back to dashboard</button>
  </section>;
}

export default VoicePhraseSettings;
