import { useEffect, useState } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';

function BuyerDashboard() {
  const { navigate } = useApp();
  const [cart, setCart] = useState([]);
  const [bookings, setBookings] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [tab, setTab] = useState(window.location.pathname === '/bookings' ? 'bookings' : 'cart');

  const load = () => Promise.all([api('/favorites/'), api('/bookings/')])
    .then(([savedProperties, requests]) => {
      setCart(savedProperties);
      setBookings(requests);
      setError('');
    })
    .catch((requestError) => setError(requestError.message))
    .finally(() => setLoading(false));

  useEffect(() => { load(); }, []);

  const hasPendingBookings = bookings.some((booking) => booking.status === 'pending');
  useEffect(() => {
    if (!hasPendingBookings) return undefined;
    const refreshBookings = async () => {
      try { setBookings(await api('/bookings/')); } catch { /* Keep the last known request status. */ }
    };
    const timer = window.setInterval(refreshBookings, 8000);
    return () => window.clearInterval(timer);
  }, [hasPendingBookings]);

  const removeFromCart = async (favoriteId) => {
    try {
      await api(`/favorites/${favoriteId}/`, { method: 'DELETE' });
      setCart((items) => items.filter((item) => item.id !== favoriteId));
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  const submitRequest = async (property) => {
    try {
      const created = await api('/bookings/', {
        method: 'POST',
        body: { property_id: Number(property.id), message: '' },
      });
      setBookings((items) => [created, ...items.filter((item) => item.id !== created.id)]);
      setTab('bookings');
      setError('');
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  return (
    <section className="dashboard-page">
      <div className="dashboard-heading">
        <div><p className="eyebrow">BUYER SPACE</p><h1>Your cart and bookings</h1><p className="muted">Browse approved properties, save places, and track admin-reviewed booking requests.</p></div>
        <button className="outline-button" type="button" onClick={() => navigate('/')}>Explore properties</button>
      </div>
      <div className="dashboard-tabs">
        <button className={tab === 'cart' ? 'active' : ''} onClick={() => setTab('cart')} type="button">Cart <span>{cart.length}</span></button>
        <button className={tab === 'bookings' ? 'active' : ''} onClick={() => setTab('bookings')} type="button">Bookings <span>{bookings.length}</span></button>
      </div>
      {error && <div className="alert error" role="alert">{error}<button className="text-button" type="button" onClick={load}>Retry</button></div>}
      {loading ? <p className="notice">Loading your cart and bookings...</p> : tab === 'cart' ? (
        cart.length ? <div className="dashboard-list">{cart.map((item) => {
          const property = item.property;
          const image = property.media?.find((media) => media.media_type === 'image')?.url;
          return <article className="saved-row" key={item.id}>
            <div className="saved-thumbnail" style={image ? { backgroundImage: `url("${image}")` } : undefined} aria-hidden="true">{image ? '' : '⌂'}</div>
            <div className="saved-copy"><h3>{property.title}</h3><p className="muted">{property.city} · ₹{Number(property.buyer_total_price ?? property.price).toLocaleString('en-IN', { maximumFractionDigits: 2 })} including commission</p></div>
            {(() => {
              const existingRequest = bookings.find((booking) => Number(booking.property?.id) === Number(property.id) && ['pending', 'approved'].includes(booking.status));
              return existingRequest
                ? <span className={`status-pill status-${existingRequest.status}`}>Request {existingRequest.status}</span>
                : <button className="primary-button compact-button" type="button" onClick={() => submitRequest(property)}>Send request</button>;
            })()}
            <button className="outline-button" type="button" onClick={() => navigate(`/property/${property.id}`)}>View property</button>
            <button className="text-button danger-text" type="button" onClick={() => removeFromCart(item.id)}>Remove</button>
          </article>;
        })}</div> : <EmptyState title="Your cart is empty" message="Add properties from Explore to keep them here." action={() => navigate('/')} />
      ) : (
        bookings.length ? <div className="dashboard-list">{bookings.map((booking) => {
          const seller = booking.property?.seller;
          const contactApproved = booking.status === 'approved';
          return <article className="request-row" key={booking.id}>
            <div className="buyer-booking-copy">
              <p className="eyebrow">BOOKING REQUEST #{booking.id}</p>
              <h3>{booking.property.title}</h3>
              <p className="muted">{booking.property.city} · Sent {new Date(booking.created_at).toLocaleDateString()}</p>
              {booking.message && <p>{booking.message}</p>}
              {contactApproved ? <div className="buyer-seller-contact">
                <strong>Seller contact</strong>
                {seller?.email && <a href={`mailto:${seller.email}`}>{seller.email}</a>}
                {seller?.phone && <a href={`tel:${seller.phone}`}>{seller.phone}</a>}
                {!seller?.email && !seller?.phone && <span>Contact details are unavailable.</span>}
              </div> : <p className="muted">Seller contact appears after admin approval.</p>}
              <button className="text-button" type="button" onClick={() => navigate(`/property/${booking.property.id}`)}>View property</button>
            </div>
            <span className={`status-pill status-${booking.status}`}>{booking.status}</span>
          </article>;
        })}</div> : <EmptyState title="No booking requests yet" message="Open a property from Explore and submit a booking request." action={() => navigate('/')} />
      )}
    </section>
  );
}

function EmptyState({ title, message, action }) {
  return <div className="empty-state"><span className="empty-icon">⌂</span><h3>{title}</h3><p>{message}</p>{action && <button className="primary-button compact-button" type="button" onClick={action}>Explore properties</button>}</div>;
}

export default BuyerDashboard;
