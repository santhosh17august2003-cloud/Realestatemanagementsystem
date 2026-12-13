import { useState } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';
import './AdminRegisterPage.css';

function AdminRegisterPage() {
  const { navigate } = useApp();
  const [form, setForm] = useState({
    username: '',
    email: '',
    first_name: '',
    last_name: '',
    password: '',
  });
  const [error, setError] = useState('');
  const [created, setCreated] = useState('');
  const [saving, setSaving] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    setCreated('');
    setSaving(true);
    try {
      const admin = await api('/admin/users/', { method: 'POST', body: form });
      setCreated(`Administrator account "${admin.username}" was created and can sign in through Admin.`);
      setForm({ username: '', email: '', first_name: '', last_name: '', password: '' });
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  };

  const update = (event) => setForm({ ...form, [event.target.name]: event.target.value });

  return (
    <section className="admin-create-page">
      <button className="admin-create-back" type="button" onClick={() => navigate('/dashboard')}>← Back to admin dashboard</button>
      <header className="admin-create-header">
        <p>ADMINISTRATION · ACCOUNT ACCESS</p>
        <h1>Register an administrator</h1>
        <span>Create another staff account. This form is available only to signed-in administrators.</span>
      </header>
      <form className="admin-create-form" onSubmit={submit}>
        {error && <div className="admin-create-message is-error" role="alert">{error}</div>}
        {created && <div className="admin-create-message is-success" role="status">{created}</div>}
        <div className="admin-create-grid">
          <label>First name<input name="first_name" value={form.first_name} onChange={update} /></label>
          <label>Last name<input name="last_name" value={form.last_name} onChange={update} /></label>
        </div>
        <label>Username<input required autoComplete="username" name="username" value={form.username} onChange={update} /></label>
        <label>Email<input required autoComplete="email" type="email" name="email" value={form.email} onChange={update} /></label>
        <label>Password<input required minLength="8" autoComplete="new-password" type="password" name="password" value={form.password} onChange={update} /></label>
        <p className="admin-create-warning">This account receives admin access to property approvals, booking reviews, and user notifications.</p>
        <div className="admin-create-actions">
          <button className="admin-create-submit" type="submit" disabled={saving}>{saving ? 'Creating account…' : 'Create administrator'}</button>
          <button className="admin-create-cancel" type="button" onClick={() => navigate('/dashboard')}>Cancel</button>
        </div>
      </form>
    </section>
  );
}

export default AdminRegisterPage;
