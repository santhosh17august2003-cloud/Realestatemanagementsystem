import { useEffect, useState } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';

const emptyForm = {
  title: '',
  description: '',
  property_type: 'building',
  address: '',
  city: '',
  price: '',
  area: '',
  area_unit: 'sq ft',
  bedrooms: '',
  bathrooms: '',
};

function PropertyForm({ propertyId }) {
  const { navigate } = useApp();
  const [form, setForm] = useState(emptyForm);
  const [files, setFiles] = useState([]);
  const [loading, setLoading] = useState(Boolean(propertyId));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  useEffect(() => {
    if (!propertyId) return;
    api(`/properties/${propertyId}/`)
      .then((property) => setForm({
        ...emptyForm,
        ...property,
        bedrooms: property.bedrooms || '',
        bathrooms: property.bathrooms || '',
      }))
      .catch((requestError) => setError(requestError.message))
      .finally(() => setLoading(false));
  }, [propertyId]);

  const update = (event) => setForm({ ...form, [event.target.name]: event.target.value });

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    setSuccess('');
    setSaving(true);
    try {
      const payload = new FormData();
      Object.entries(form).forEach(([key, value]) => {
        if (value !== '' && key !== 'id' && key !== 'status' && key !== 'rejection_reason') {
          payload.append(key, value);
        }
      });
      files.forEach(({ file, type }) => {
        payload.append('uploaded_files', file);
        payload.append('media_types', type);
      });
      await api(propertyId ? `/properties/${propertyId}/` : '/properties/', {
        method: propertyId ? 'PATCH' : 'POST',
        body: payload,
      });
      setSuccess('Property submitted for admin review.');
      window.setTimeout(() => navigate('/dashboard'), 700);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <p className="notice">Loading property...</p>;

  return (
    <section className="form-page">
      <button className="back-link" type="button" onClick={() => navigate('/dashboard')}>← Back to dashboard</button>
      <div className="section-heading">
        <p className="eyebrow">SELLER WORKSPACE</p>
        <h1>{propertyId ? 'Edit your listing' : 'Create a property listing'}</h1>
        <p className="muted">Every new or edited listing is reviewed before appearing publicly.</p>
      </div>
      <form className="form-card property-form" onSubmit={submit}>
        {error && <div className="alert error">{error}</div>}
        {success && <div className="alert success">{success}</div>}
        <label>Listing title<input required maxLength="160" name="title" value={form.title} onChange={update} /></label>
        <label>Description<textarea required rows="5" name="description" value={form.description} onChange={update} /></label>
        <div className="form-grid">
          <label>Property type<select name="property_type" value={form.property_type} onChange={update}>
            <option value="land">Land</option><option value="building">Building</option>
            <option value="apartment">Apartment</option><option value="commercial">Commercial</option>
          </select></label>
          <label>Price (USD)<input required min="0" step="0.01" type="number" name="price" value={form.price} onChange={update} /></label>
          <label>Street address<input required name="address" value={form.address} onChange={update} /></label>
          <label>City<input required name="city" value={form.city} onChange={update} /></label>
          <label>Area<input required min="0" step="0.01" type="number" name="area" value={form.area} onChange={update} /></label>
          <label>Area unit<input required name="area_unit" value={form.area_unit} onChange={update} /></label>
          <label>Bedrooms (optional)<input min="0" type="number" name="bedrooms" value={form.bedrooms} onChange={update} /></label>
          <label>Bathrooms (optional)<input min="0" type="number" name="bathrooms" value={form.bathrooms} onChange={update} /></label>
        </div>
        <label>Photos and documents (max 10 MB per file)
          <input
            multiple
            type="file"
            accept=".jpg,.jpeg,.png,.webp,.pdf,.doc,.docx"
            onChange={(event) => setFiles(Array.from(event.target.files || []).map((file) => ({
              file,
              type: file.type.startsWith('image/') ? 'image' : 'document',
            })))}
          />
        </label>
        {files.length > 0 && <p className="muted">{files.length} file(s) selected</p>}
        <button className="primary-button" disabled={saving} type="submit">
          {saving ? 'Submitting…' : propertyId ? 'Save changes for review' : 'Submit listing for review'}
        </button>
      </form>
    </section>
  );
}

export default PropertyForm;
