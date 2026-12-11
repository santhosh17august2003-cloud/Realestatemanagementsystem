import { useEffect, useState } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';

function PropertyDetailPage({ propertyId, user }) {
  const { navigate } = useApp();
  const [property, setProperty] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [notice, setNotice] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api(`/properties/${propertyId}/`)
      .then(setProperty)
      .catch((requestError) => setError(requestError.message))
      .finally(() => setLoading(false));
  }, [propertyId]);

  const submitBooking = async (event) => {
    event.preventDefault();
    if (!user) {
      navigate('/login');
      return;
    }
    setSaving(true);
    setNotice('');
    try {
      await api('/bookings/', { method: 'POST', body: { property_id: Number(propertyId), message } });
      setNotice('Your request has been sent to the admin team for review.');
      setMessage('');
    } catch (requestError) {
      setNotice(requestError.message);
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <p className="notice">Loading property details...</p>;
  if (error || !property) return <div className="alert error">{error || 'Property not found.'}<button type="button" className="text-button" onClick={() => navigate('/')}>Back to properties</button></div>;
  const photos = property.media?.filter((item) => item.media_type === 'image') || [];

  return (
    <section className="detail-page">
      <button className="back-link" type="button" onClick={() => navigate('/')}>← All properties</button>
      <div className="detail-layout">
        <div>
          <div className={`detail-cover ${photos[0] ? 'has-photo' : ''}`} style={photos[0] ? { backgroundImage: `url("${photos[0].url}")` } : undefined}>
            {!photos[0] && <span>{property.property_type}</span>}
          </div>
          {photos.length > 1 && <div className="photo-strip">{photos.slice(1).map((photo) => <img key={photo.id} src={photo.url} alt={`${property.title} view`} />)}</div>}
          <div className="detail-description">
            <p className="eyebrow">{property.property_code} · {property.property_type} · {property.city}</p>
            <h1>{property.title}</h1>
            <p className="muted">{property.address}, {property.city}</p>
            <div className="detail-facts"><span>{property.area} {property.area_unit}</span>{property.bedrooms ? <span>{property.bedrooms} bedrooms</span> : null}{property.bathrooms ? <span>{property.bathrooms} bathrooms</span> : null}</div>
            <h2>About this property</h2><p className="description-copy">{property.description}</p>
            {property.media?.some((item) => item.media_type === 'document') && (
              <div className="document-list"><h3>Property documents</h3>{property.media.filter((item) => item.media_type === 'document').map((doc) => <a key={doc.id} href={doc.url} target="_blank" rel="noreferrer">{doc.file_name} ↗</a>)}</div>
            )}
          </div>
        </div>
        <aside className="detail-aside">
          <p className="eyebrow">ASKING PRICE</p>
          <div className="detail-price">${Number(property.price).toLocaleString()}</div>
          <p className="muted">Listed by {property.seller?.first_name || property.seller?.username}</p>
          {notice && <div className="alert success">{notice}</div>}
          {property.status === 'sold' ? (
            <div className="sold-notice" role="status">SOLD — this property is no longer available for requests.</div>
          ) : user?.role === 'buyer' ? (
            <form onSubmit={submitBooking}>
              <label>Send a request<textarea rows="4" placeholder="Tell us when you’d like to visit or ask a question." value={message} onChange={(event) => setMessage(event.target.value)} /></label>
              <button className="primary-button" disabled={saving} type="submit">{saving ? 'Sending…' : 'Request a viewing'}</button>
            </form>
          ) : !user ? (
            <button className="primary-button" type="button" onClick={() => navigate('/login')}>Log in to request a viewing</button>
          ) : <p className="muted">Buyer accounts can submit viewing requests.</p>}
          <div className="review-note"><span>✓</span> {property.status === 'sold' ? 'This property has been sold.' : 'This listing has been reviewed and approved.'}</div>
        </aside>
      </div>
    </section>
  );
}

export default PropertyDetailPage;
