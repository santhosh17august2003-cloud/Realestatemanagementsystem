import { useState } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';

const resetParams = new URLSearchParams(window.location.search);

function PasswordResetConfirmPage() {
  const { navigate } = useApp();
  const uid = resetParams.get('uid') || '';
  const token = resetParams.get('token') || '';
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState('');
  const [complete, setComplete] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    if (!uid || !token) {
      setError('This password reset link is incomplete. Request a new link.');
      return;
    }
    if (password !== confirmPassword) {
      setError('The passwords do not match.');
      return;
    }
    setSubmitting(true);
    try {
      await api('/auth/password-reset/confirm/', {
        method: 'POST',
        body: { uid, token, new_password: password },
      });
      setComplete(true);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="auth-page">
      <div className="auth-aside">
        <p className="eyebrow">ACCOUNT RECOVERY</p>
        <h1>Choose a new password.</h1>
        <p>For your protection, reset links expire and can only be used once.</p>
      </div>
      <form className="form-card auth-card" onSubmit={submit}>
        <p className="eyebrow">NEW PASSWORD</p>
        <h2>Reset your password</h2>
        {complete ? (
          <div className="alert success" role="status">Your password has been updated. You can now sign in.</div>
        ) : (
          <>
            {error && <div className="alert error" role="alert">{error}</div>}
            <label>New password<input required minLength="8" autoComplete="new-password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} /></label>
            <label>Confirm password<input required minLength="8" autoComplete="new-password" type="password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} /></label>
            <button className="primary-button" type="submit" disabled={submitting}>{submitting ? 'Updating password…' : 'Update password'}</button>
          </>
        )}
        <p className="form-footnote"><button type="button" className="text-button" onClick={() => navigate('/login')}>Go to login</button></p>
      </form>
    </section>
  );
}

export default PasswordResetConfirmPage;
