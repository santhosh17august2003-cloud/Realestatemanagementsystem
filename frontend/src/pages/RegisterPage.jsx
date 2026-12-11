import { useState } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';

function RegisterPage() {
  const { navigate } = useApp();
  const [form, setForm] = useState({
    username: '', email: '', password: '', first_name: '', last_name: '', role: 'buyer', phone: '',
  });
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  const update = (event) => setForm({ ...form, [event.target.name]: event.target.value });
  const submit = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError('');
    try {
      await api('/auth/register/', { method: 'POST', body: form, authenticated: false });
      navigate('/login');
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="auth-page">
      <div className="auth-aside">
        <p className="eyebrow">FIND YOUR PLACE</p>
        <h1>Make room for what’s next.</h1>
        <p>Join a thoughtful community of buyers and property owners.</p>
      </div>
      <form className="form-card auth-card" onSubmit={submit}>
        <p className="eyebrow">GET STARTED</p>
        <h2>Create your account</h2>
        <p className="muted">Choose how you’d like to use Haven Properties.</p>
        {error && <div className="alert error">{error}</div>}
        <label>Account type<select name="role" value={form.role} onChange={update}>
          <option value="buyer">Buyer</option><option value="seller">Seller</option>
        </select></label>
        <div className="form-grid">
          <label>First name<input name="first_name" value={form.first_name} onChange={update} /></label>
          <label>Last name<input name="last_name" value={form.last_name} onChange={update} /></label>
        </div>
        <label>Username<input required autoComplete="username" name="username" value={form.username} onChange={update} /></label>
        <label>Email<input required autoComplete="email" type="email" name="email" value={form.email} onChange={update} /></label>
        <label>Phone<input name="phone" autoComplete="tel" value={form.phone} onChange={update} /></label>
        <label>Password<input required minLength="8" autoComplete="new-password" type="password" name="password" value={form.password} onChange={update} /></label>
        <button className="primary-button" disabled={saving} type="submit">{saving ? 'Creating account…' : 'Create account'}</button>
        <p className="form-footnote">Already registered? <button type="button" className="text-button" onClick={() => navigate('/login')}>Log in</button></p>
      </form>
    </section>
  );
}

export default RegisterPage;
