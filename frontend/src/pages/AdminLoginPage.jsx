import { useState } from 'react';
import { useApp } from '../AppContext';
import VoiceLoginGate from '../components/VoiceLoginGate';
import './AdminLoginPage.css';

function AdminLoginPage({ onAdminLogin, registrationFlow = false }) {
  const { navigate } = useApp();
  const [credentials, setCredentials] = useState({ username: '', password: '' });
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      await onAdminLogin(credentials);
    } catch (loginError) {
      setError(loginError.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="admin-login-page">
      <section className="admin-login-intro">
        <span className="admin-login-icon" aria-hidden="true">H</span>
        <p className="admin-login-eyebrow">HAVEN · SECURE ACCESS</p>
        <h1>Administrator<br />sign in</h1>
        <p>{registrationFlow
          ? 'Sign in with an existing administrator account to open the admin dashboard.'
          : 'Review property submissions, manage booking requests, and keep the marketplace moving.'}</p>
      </section>

      <VoiceLoginGate label="admin login" username={credentials.username} onUsernameChange={(event) => setCredentials({ ...credentials, username: event.target.value })}>
      <form className="admin-login-form" onSubmit={submit}>
        <div>
          <p className="admin-login-eyebrow">ADMIN PORTAL</p>
          <h2>Welcome back</h2>
          <p className="admin-login-help">Sign in with your administrator username and password.</p>
        </div>
        {error && <div className="admin-login-error" role="alert">{error}</div>}
        <input type="hidden" name="username" value={credentials.username} />
        <label>
          Password
          <input
            required
            autoComplete="current-password"
            type="password"
            name="password"
            value={credentials.password}
            onChange={(event) => setCredentials({ ...credentials, password: event.target.value })}
          />
        </label>
        <button className="admin-login-submit" type="submit" disabled={submitting}>
          {submitting ? 'Verifying access…' : 'Sign in to admin'}
        </button>
        <button className="admin-login-back" type="button" onClick={() => navigate('/password-reset')}>
          Forgot password?
        </button>
        {registrationFlow ? (
          <p className="admin-login-registration-note">After signing in, choose Register admin from the dashboard.</p>
        ) : (
          <button className="admin-login-register" type="button" onClick={() => navigate('/admin/register')}>
            Register admin account
          </button>
        )}
        <button className="admin-login-back" type="button" onClick={() => navigate('/')}>
          Back to property listings
        </button>
      </form>
      </VoiceLoginGate>
    </section>
  );
}

export default AdminLoginPage;
