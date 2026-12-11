import { useEffect, useState } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';

function SellerDashboard() {
  const { navigate } = useApp();
  const [properties, setProperties] = useState([]);
  const [bookings, setBookings] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = () => Promise.all([
    api('/properties/mine/'),
    api('/bookings/'),
    api('/notifications/'),
  ]).then(([listings, approvedBookings, messages]) => {
    setProperties(listings);
    setBookings(approvedBookings);
    setNotifications(messages);
  }).catch((requestError) => setError(requestError.message)).finally(() => setLoading(false));
  useEffect(() => { load(); }, []);

  const removeProperty = async (property) => {
    if (!window.confirm(`Remove "${property.title}"?`)) return;
    try {
      await api(`/properties/${property.id}/`, { method: 'DELETE' });
      setProperties((items) => items.filter((item) => item.id !== property.id));
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  const markAsSold = async (property) => {
    setError('');
    try {
      const updated = await api(`/properties/${property.id}/mark-sold/`, { method: 'POST' });
      setProperties((items) => items.map((item) => item.id === updated.id ? updated : item));
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  return (
    <section className="dashboard-page">
      <div className="dashboard-heading">
        <div><p className="eyebrow">SELLER WORKSPACE</p><h1>Your property listings</h1><p className="muted">Create and manage listings submitted under your account.</p></div>
        <button className="primary-button compact-button" type="button" onClick={() => navigate('/seller/new')}>＋ Add a property</button>
      </div>
      {error && <div className="alert error">{error}<button className="text-button" type="button" onClick={() => { setError(''); setLoading(true); load(); }}>Retry</button></div>}
      {loading ? <p className="notice">Loading your listings...</p> : (
        <>
          <div className="stat-grid">
            <Stat label="Your listings" value={properties.length} />
            <Stat label="Under review" value={properties.filter((item) => item.status === 'pending').length} />
            <Stat label="Approved requests" value={bookings.length} />
          </div>
          <div className="dashboard-section-title"><h2>Listings</h2><span className="muted">Only you can manage your submitted properties.</span></div>
          {properties.length ? <div className="dashboard-list">{properties.map((property) => <article className="seller-property-row" key={property.id}>
            <div className="saved-thumbnail" style={property.media?.find((media) => media.media_type === 'image') ? { backgroundImage: `url("${property.media.find((media) => media.media_type === 'image').url}")` } : undefined}>⌂</div>
            <div className="seller-property-copy"><h3>{property.title}</h3><p className="muted">{property.property_code} · {property.city} · ${Number(property.price).toLocaleString()}</p>{property.rejection_reason && <p className="rejection-reason">{property.rejection_reason}</p>}</div>
            <span className={`status-pill status-${property.status}`}>{property.status}</span>
            {property.status === 'approved' && <button className="outline-button" type="button" onClick={() => markAsSold(property)}>Mark as sold</button>}
            {property.status !== 'approved' && property.status !== 'sold' && <button className="outline-button" type="button" onClick={() => navigate(`/seller/edit/${property.id}`)}>Edit</button>}
            {property.status !== 'approved' && property.status !== 'sold' && <button className="text-button danger-text" type="button" onClick={() => removeProperty(property)}>Remove</button>}
          </article>)}</div> : <div className="empty-state"><span className="empty-icon">⌂</span><h3>Start with your first listing</h3><p>Share the details and documents for a property you own.</p></div>}
          <div className="dashboard-section-title spaced-title"><div><p className="eyebrow">APPROVED REQUESTS</p><h2>Buyer contacts</h2></div><span className="muted">Contact details are shown only after admin approval.</span></div>
          {bookings.length ? <div className="dashboard-list">{bookings.map((booking) => <article className="request-row" key={booking.id}>
            <div><h3>{booking.property.title}</h3><p className="muted">Approved {new Date(booking.reviewed_at || booking.created_at).toLocaleDateString()}</p><p>{booking.message || 'No note from buyer.'}</p></div>
            {booking.buyer_contact && <div className="buyer-contact"><strong>{booking.buyer_contact.name}</strong><a href={`mailto:${booking.buyer_contact.email}`}>{booking.buyer_contact.email}</a>{booking.buyer_contact.phone && <a href={`tel:${booking.buyer_contact.phone}`}>{booking.buyer_contact.phone}</a>}</div>}
          </article>)}</div> : <p className="muted">Approved buyer requests will appear here.</p>}
          {notifications.length > 0 && <div className="notice-block"><h3>Recent updates</h3>{notifications.slice(0, 4).map((item) => <p key={item.id}>{item.message}</p>)}</div>}
        </>
      )}
    </section>
  );
}

function Stat({ label, value }) {
  return <div className="stat-card"><span className="muted">{label}</span><strong>{value}</strong></div>;
}

export default SellerDashboard;
