import { useState } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';

function PasswordResetRequestPage() {
  const { navigate } = useApp();
  const [email, setEmail] = useState('');
  const [error, setError] = useState('');
  const [sent, setSent] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      await api('/auth/password-reset/', { method: 'POST', body: { email } });
      setSent(true);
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
        <h1>Get back to your account.</h1>
        <p>We’ll send a secure, time-limited password reset link if an account matches your email.</p>
      </div>
      <form className="form-card auth-card" onSubmit={submit}>
        <p className="eyebrow">RESET PASSWORD</p>
        <h2>Forgot your password?</h2>
        {sent ? (
          <div className="alert success" role="status">
            If an account exists for that email, a reset link has been sent. In local development, check the Django server console.
          </div>
        ) : (
          <>
            <p className="muted">This works for Buyer, Seller, and Admin accounts.</p>
            {error && <div className="alert error" role="alert">{error}</div>}
            <label>Email<input required autoComplete="email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} /></label>
            <button className="primary-button" type="submit" disabled={submitting}>{submitting ? 'Sending link…' : 'Send reset link'}</button>
          </>
        )}
        <p className="form-footnote"><button type="button" className="text-button" onClick={() => navigate('/login')}>Back to login</button></p>
      </form>
    </section>
  );
}

export default PasswordResetRequestPage;
