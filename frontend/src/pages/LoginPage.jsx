import { useState } from 'react';
import { useApp } from '../AppContext';

function LoginPage({ onLogin }) {
  const { navigate } = useApp();
  const [form, setForm] = useState({ username: '', password: '' });
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    setSaving(true);
    try {
      await onLogin(form);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="auth-page">
      <div className="auth-aside">
        <p className="eyebrow">WELCOME BACK</p>
        <h1>Your next chapter starts here.</h1>
        <p>Sign in to manage listings, save places, and follow your requests.</p>
      </div>
      <form className="form-card auth-card" onSubmit={submit}>
        <p className="eyebrow">ACCOUNT ACCESS</p>
        <h2>Log in to Haven</h2>
        {error && <div className="alert error">{error}</div>}
        <label>Username<input required autoComplete="username" name="username" value={form.username} onChange={(event) => setForm({ ...form, username: event.target.value })} /></label>
        <label>Password<input required autoComplete="current-password" type="password" name="password" value={form.password} onChange={(event) => setForm({ ...form, password: event.target.value })} /></label>
        <button type="button" className="text-button forgot-password" onClick={() => navigate('/password-reset')}>Forgot password?</button>
        <button className="primary-button" disabled={saving} type="submit">{saving ? 'Signing in…' : 'Log in'}</button>
        <p className="form-footnote">New to Haven? <button type="button" className="text-button" onClick={() => navigate('/register')}>Create an account</button></p>
      </form>
    </section>
  );
}

export default LoginPage;
