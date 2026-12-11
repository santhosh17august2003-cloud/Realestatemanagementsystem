import { useEffect, useState } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';

function BuyerDashboard() {
  const { navigate } = useApp();
  const [favorites, setFavorites] = useState([]);
  const [bookings, setBookings] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [tab, setTab] = useState('watchlist');

  const load = () => Promise.all([
    api('/favorites/'),
    api('/bookings/'),
    api('/notifications/'),
  ]).then(([saved, requests, messages]) => {
    setFavorites(saved);
    setBookings(requests);
    setNotifications(messages);
  }).catch((requestError) => setError(requestError.message)).finally(() => setLoading(false));
  useEffect(() => { load(); }, []);

  const removeFavorite = async (id) => {
    try {
      await api(`/favorites/${id}/`, { method: 'DELETE' });
      setFavorites((current) => current.filter((item) => item.id !== id));
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  return (
    <section className="dashboard-page">
      <div className="dashboard-heading">
        <div><p className="eyebrow">YOUR BUYER SPACE</p><h1>Your saved places</h1><p className="muted">Keep your shortlist and requests together.</p></div>
        <button className="outline-button" type="button" onClick={() => navigate('/')}>Explore properties</button>
      </div>
      <div className="dashboard-tabs">
        <button className={tab === 'watchlist' ? 'active' : ''} onClick={() => setTab('watchlist')} type="button">Watchlist <span>{favorites.length}</span></button>
        <button className={tab === 'requests' ? 'active' : ''} onClick={() => setTab('requests')} type="button">My requests <span>{bookings.length}</span></button>
        <button className={tab === 'updates' ? 'active' : ''} onClick={() => setTab('updates')} type="button">Updates <span>{notifications.filter((item) => !item.read_at).length}</span></button>
      </div>
      {error && <div className="alert error">{error}<button className="text-button" type="button" onClick={() => { setError(''); setLoading(true); load(); }}>Retry</button></div>}
      {loading ? <p className="notice">Loading your buyer workspace...</p> : tab === 'watchlist' ? (
        favorites.length ? <div className="dashboard-list">{favorites.map((item) => <article className="saved-row" key={item.id}>
          <div className="saved-thumbnail" style={item.property.media?.find((media) => media.media_type === 'image') ? { backgroundImage: `url("${item.property.media.find((media) => media.media_type === 'image').url}")` } : undefined}>⌂</div>
          <div className="saved-copy"><h3>{item.property.title}</h3><p className="muted">{item.property.city} · ${Number(item.property.price).toLocaleString()}</p></div>
          <button className="outline-button" type="button" onClick={() => navigate(`/property/${item.property.id}`)}>View</button>
          <button className="text-button danger-text" type="button" onClick={() => removeFavorite(item.id)}>Remove</button>
        </article>)}</div> : <EmptyState title="Your watchlist is waiting" message="Save properties you love to compare them here." action={() => navigate('/')} />
      ) : tab === 'requests' ? (
        bookings.length ? <div className="dashboard-list">{bookings.map((booking) => <article className="request-row" key={booking.id}>
          <div><p className="eyebrow">REQUEST #{booking.id}</p><h3>{booking.property.title}</h3><p className="muted">{booking.property.city} · Submitted {new Date(booking.created_at).toLocaleDateString()}</p>{booking.message && <p>{booking.message}</p>}</div>
          <span className={`status-pill status-${booking.status}`}>{booking.status}</span>
        </article>)}</div> : <EmptyState title="No viewing requests yet" message="When you find a place you love, send a request to get started." action={() => navigate('/')} />
      ) : (
        notifications.length ? <div className="dashboard-list">{notifications.map((item) => <article className="notification-row" key={item.id}><span className={item.read_at ? 'notification-dot read' : 'notification-dot'} /><div><p>{item.message}</p><small className="muted">{new Date(item.created_at).toLocaleString()}</small></div></article>)}</div> : <EmptyState title="You’re all caught up" message="Updates about your requests will appear here." />
      )}
    </section>
  );
}

function EmptyState({ title, message, action }) {
  return <div className="empty-state"><span className="empty-icon">⌂</span><h3>{title}</h3><p>{message}</p>{action && <button className="primary-button compact-button" type="button" onClick={action}>Browse properties</button>}</div>;
}

export default BuyerDashboard;
