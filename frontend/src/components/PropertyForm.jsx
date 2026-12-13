import { useEffect, useState } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';
import ImageGallery from './ImageGallery';

const emptyForm = {
  title: '',
  description: '',
  property_type: 'building',
  listing_type: 'sale',
  address: '',
  city: '',
  locality: '',
  state: '',
  pincode: '',
  price: '',
  area: '',
  area_unit: 'sq ft',
  land_area: '',
  land_area_unit: 'sq ft',
  built_up_area: '',
  built_up_area_unit: 'sq ft',
  bedrooms: '',
  bathrooms: '',
};

function PropertyForm({ propertyId }) {
  const { navigate } = useApp();
  const [form, setForm] = useState(emptyForm);
  const [files, setFiles] = useState([]);
  const [previewImages, setPreviewImages] = useState([]);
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

  useEffect(() => {
    const previews = files.filter(({ type }) => type === 'image').map(({ file, uploadId }) => ({
      id: uploadId,
      url: URL.createObjectURL(file),
    }));
    setPreviewImages(previews);
    return () => previews.forEach((preview) => URL.revokeObjectURL(preview.url));
  }, [files]);

  const existingImages = form.media?.filter((item) => item.media_type === 'image') || [];
  const totalImageCount = existingImages.length + previewImages.length;
  const requiresPattaPdf = ['land', 'building'].includes(form.property_type);
  const hasExistingPattaPdf = form.media?.some((item) => item.media_type === 'document' && item.file_name?.toLowerCase().endsWith('.pdf')) || false;
  const hasSelectedPattaPdf = files.some(({ file, type }) => type === 'document' && file.name.toLowerCase().endsWith('.pdf'));
  const needsPattaPdf = requiresPattaPdf && !hasExistingPattaPdf && !hasSelectedPattaPdf;

  const addFiles = (event, type) => {
    const selected = Array.from(event.target.files || []).map((file, index) => ({
      file,
      type,
      uploadId: `${Date.now()}-${index}-${Math.random().toString(36).slice(2)}`,
    }));
    setFiles((current) => [...current, ...selected]);
    event.target.value = '';
  };

  const removeSelectedFile = (uploadIdToRemove) => {
    setFiles((current) => current.filter(({ uploadId }) => uploadId !== uploadIdToRemove));
  };

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    setSuccess('');
    if (totalImageCount < 5) {
      setError(`Upload at least 5 property images. ${5 - totalImageCount} more image(s) needed.`);
      return;
    }
    if (needsPattaPdf) {
      setError('Land and building listings require a patta or ownership document in PDF format.');
      return;
    }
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
      const savedProperty = await api(propertyId ? `/properties/${propertyId}/` : '/properties/', {
        method: propertyId ? 'PATCH' : 'POST',
        body: payload,
      });
      setSuccess(propertyId ? 'Property updated and submitted for admin review.' : 'Property submitted. Opening your plans and payment options...');
      window.setTimeout(() => navigate(propertyId ? '/dashboard' : `/seller/premium?propertyId=${savedProperty.id}`), 700);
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
        {error && <div className="alert error">{error}{error.includes('seller_verification') && <button className="text-button" type="button" onClick={() => navigate('/dashboard?tab=verification')}>Submit seller verification</button>}</div>}
        {success && <div className="alert success">{success}</div>}
        <label>Listing title<input required maxLength="160" name="title" value={form.title} onChange={update} /></label>
        <label>Description<textarea required rows="5" name="description" value={form.description} onChange={update} /></label>
        <div className="form-grid">
          <label>Property type<select name="property_type" value={form.property_type} onChange={update}>
            <option value="land">Land</option><option value="building">Building</option>
            <option value="apartment">Apartment</option><option value="commercial">Commercial</option>
          </select></label>
          <label>Listing type<select name="listing_type" value={form.listing_type} onChange={update}><option value="sale">For sale</option><option value="rent">For rent</option></select></label>
          <label>Price (INR)<input required min="0" step="0.01" type="number" name="price" value={form.price} onChange={update} /></label>
          <label>Street address<input required name="address" value={form.address} onChange={update} /></label>
          <label>City<input required name="city" value={form.city} onChange={update} /></label>
          <label>Locality<input name="locality" value={form.locality} onChange={update} /></label>
          <label>State<input name="state" value={form.state} onChange={update} /></label>
          <label>Pincode<input name="pincode" value={form.pincode} onChange={update} /></label>
          <label>Area<input required min="0" step="0.01" type="number" name="area" value={form.area} onChange={update} /></label>
          <label>Area unit<input required name="area_unit" value={form.area_unit} onChange={update} /></label>
          <label>Land area<input min="0" step="0.01" type="number" name="land_area" value={form.land_area} onChange={update} /></label>
          <label>Land area unit<input name="land_area_unit" value={form.land_area_unit} onChange={update} /></label>
          <label>Built-up area<input min="0" step="0.01" type="number" name="built_up_area" value={form.built_up_area} onChange={update} /></label>
          <label>Built-up area unit<input name="built_up_area_unit" value={form.built_up_area_unit} onChange={update} /></label>
          <label>Bedrooms (optional)<input min="0" type="number" name="bedrooms" value={form.bedrooms} onChange={update} /></label>
          <label>Bathrooms (optional)<input min="0" type="number" name="bathrooms" value={form.bathrooms} onChange={update} /></label>
        </div>
        <div className="property-photo-upload">
          <div className="property-photo-upload-heading"><div><strong>Property photos</strong><span>Minimum 5 images · JPG, PNG, or WebP · Max 10 MB each</span></div><span className={`photo-count ${totalImageCount >= 5 ? 'is-complete' : ''}`}>{totalImageCount} / 5 minimum</span></div>
          <input
            multiple
            type="file"
            accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
            onChange={(event) => addFiles(event, 'image')}
          />
          {totalImageCount < 5 && <p className="photo-requirement-note">Select at least {5 - totalImageCount} more photo(s) before submitting.</p>}
          <ImageGallery photos={[...existingImages, ...previewImages]} title={form.title || 'Property preview'} compact />
          {files.filter(({ type }) => type === 'image').length > 0 && <ul className="selected-file-list">{files.filter(({ type }) => type === 'image').map(({ file, uploadId }) => <li key={uploadId}><span>{file.name}</span><button type="button" className="text-button danger-text" onClick={() => removeSelectedFile(uploadId)}>Remove</button></li>)}</ul>}
        </div>
        <label>Property documents {requiresPattaPdf ? '(PDF patta / ownership proof required)' : '(optional, max 10 MB per file)'}
          <input multiple type="file" accept=".pdf,.doc,.docx,application/pdf" required={needsPattaPdf} onChange={(event) => addFiles(event, 'document')} />
        </label>
        {files.filter(({ type }) => type === 'document').length > 0 && <p className="muted">{files.filter(({ type }) => type === 'document').length} document(s) selected</p>}
        <button className="primary-button" disabled={saving} type="submit">
          {saving ? 'Submitting…' : propertyId ? 'Save changes for review' : 'Submit listing for review'}
        </button>
      </form>
    </section>
  );
}

export default PropertyForm;
