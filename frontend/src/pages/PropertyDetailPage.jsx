import { useCallback, useEffect, useState } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';
import ImageGallery from '../components/ImageGallery';

function PropertyDetailPage({ propertyId, user }) {
  const { navigate } = useApp();
  const [property, setProperty] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [notice, setNotice] = useState('');
  const [saving, setSaving] = useState(false);
  const [currentBooking, setCurrentBooking] = useState(null);

  useEffect(() => {
    setLoading(true);
    const loadDetail = async () => {
      if (user?.role === 'buyer') {
        try {
          const items = await api('/bookings/');
          setCurrentBooking(items.find((item) => Number(item.property?.id) === Number(propertyId)) || null);
        } catch {
          setCurrentBooking(null);
        }
      } else {
        setCurrentBooking(null);
      }
      setProperty(await api(`/properties/${propertyId}/`));
    };
    loadDetail()
      .catch((requestError) => setError(requestError.message))
      .finally(() => setLoading(false));
  }, [propertyId, user?.role]);

  const refreshProperty = useCallback(async () => {
    if (user?.role === 'buyer') {
      const items = await api('/bookings/');
      setCurrentBooking(items.find((item) => Number(item.property?.id) === Number(propertyId)) || null);
    }
    setProperty(await api(`/properties/${propertyId}/`));
  }, [propertyId, user?.role]);

  useEffect(() => {
    if (user?.role !== 'buyer' || currentBooking?.status !== 'pending') return undefined;
    const refreshTimer = window.setInterval(() => {
      refreshProperty().catch(() => {});
    }, 8000);
    return () => window.clearInterval(refreshTimer);
  }, [currentBooking?.status, refreshProperty, user?.role]);

  const submitBooking = async (event) => {
    event.preventDefault();
    if (!user) {
      navigate('/login');
      return;
    }
    setSaving(true);
    setNotice('');
    try {
      const created = await api('/bookings/', { method: 'POST', body: { property_id: Number(propertyId), message } });
      setCurrentBooking(created);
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
  const bookingApproved = currentBooking?.status === 'approved';

  return (
    <section className="detail-page">
      <button className="back-link" type="button" onClick={() => navigate('/')}>← All properties</button>
      <div className="detail-layout">
        <div>
          {photos.length ? <ImageGallery photos={photos} title={property.title} /> : <div className="detail-cover"><span>{property.property_type}</span></div>}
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
          <p className="eyebrow">PRICE INCLUDING {Number(property.commission_rate_percent || 1)}% COMMISSION</p>
          <div className="detail-price">₹{Number(property.buyer_total_price ?? property.price).toLocaleString('en-IN', { minimumFractionDigits: 0, maximumFractionDigits: 2 })}</div>
          {user?.role === 'buyer' && bookingApproved && <p className="muted">Listed by {property.seller?.first_name || property.seller?.username}</p>}
          {user?.role === 'seller' && <p className="muted">Your listing</p>}
          {notice && <div className="alert success">{notice}</div>}
          {property.status === 'sold' || property.status === 'rented' ? (
            <div className="sold-notice" role="status">{property.status === 'rented' ? 'RENTED' : 'SOLD'} — this property is no longer available for requests.</div>
          ) : user?.role === 'buyer' ? (
            <div className="property-actions">
              <p className="eyebrow">BOOKING</p>
              {bookingApproved ? <>
                <div className="premium-contact-details"><strong>Seller contact</strong>{property.seller?.email && <a href={`mailto:${property.seller.email}`}>{property.seller.email}</a>}{property.seller?.phone && <a href={`tel:${property.seller.phone}`}>{property.seller.phone}</a>}{!property.seller?.email && !property.seller?.phone && <p>Seller contact details are unavailable.</p>}</div>
                <p className="notice">Your booking request was approved. You can now contact the seller.</p>
              </> : currentBooking?.status === 'pending' ? <>
                <div className="premium-contact-details"><strong>Seller contact is private</strong><p>Contact details appear after admin approval.</p></div>
                <p className="notice">Your buyer request is awaiting admin review.</p>
                <button className="outline-button" type="button" onClick={refreshProperty}>Refresh request status</button>
              </> : <form onSubmit={submitBooking}>
                {currentBooking?.status === 'rejected' && <p className="rejection-reason">Your earlier booking request was declined. You can submit a new request.</p>}
                <div className="premium-contact-details"><strong>Seller contact is private</strong><p>Submit a booking request. Contact details appear after admin approval.</p></div>
                <label>Booking request note<textarea rows="3" placeholder="Add a note for the booking review." value={message} onChange={(event) => setMessage(event.target.value)} /></label>
                <button className="primary-button" disabled={saving} type="submit">Submit booking request</button>
              </form>}
            </div>
          ) : !user ? (
            <button className="primary-button" type="button" onClick={() => navigate('/login')}>Log in to submit a booking request</button>
          ) : <p className="muted">Buyer accounts can submit viewing requests.</p>}
          <div className="review-note"><span>✓</span> {property.status === 'sold' ? 'This property has been sold.' : property.status === 'rented' ? 'This property has been rented.' : 'This listing has been reviewed and approved.'}</div>
        </aside>
      </div>
    </section>
  );
}

export default PropertyDetailPage;
