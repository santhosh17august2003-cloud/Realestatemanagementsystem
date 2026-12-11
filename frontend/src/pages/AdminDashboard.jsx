import { useEffect, useState } from 'react';
import { api, apiBlob } from '../api';
import { useApp } from '../AppContext';
import './AdminDashboard.css';

function AdminDashboard() {
  const { navigate } = useApp();
  const [properties, setProperties] = useState([]);
  const [bookings, setBookings] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [tab, setTab] = useState('properties');
  const [reason, setReason] = useState({});

  const load = () => Promise.all([
    api('/properties/'),
    api('/bookings/'),
    api('/notifications/'),
  ]).then(([listingData, bookingData, notificationData]) => {
    setProperties(listingData);
    setBookings(bookingData);
    setNotifications(notificationData);
  }).catch((requestError) => setError(requestError.message)).finally(() => setLoading(false));

  useEffect(() => { load(); }, []);

  const review = async (kind, id, decision) => {
    setError('');
    try {
      await api(`/${kind}/${id}/review/`, {
        method: 'POST',
        body: { status: decision, reason: reason[id] || '' },
      });
      await load();
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  const markRead = async (id) => {
    try {
      const updated = await api(`/notifications/${id}/read/`, { method: 'POST' });
      setNotifications((items) => items.map((item) => item.id === id ? updated : item));
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  const pendingProperties = properties.filter((item) => item.status === 'pending');
  const pendingBookings = bookings.filter((item) => item.status === 'pending');

  return (
    <section className="admin-page">
      <header className="admin-header">
        <div>
          <p className="admin-kicker">HAVEN · ADMINISTRATION</p>
          <h1>Review workspace</h1>
          <p className="admin-subtitle">Verify seller listings and manage buyer requests.</p>
        </div>
        <div className="admin-header-actions">
          <button className="admin-register-button" type="button" onClick={() => navigate('/admin/approved-properties')}>Approved listings</button>
          <button className="admin-register-button" type="button" onClick={() => navigate('/admin/users/new')}>＋ Register admin</button>
          <div className="admin-header-mark" aria-hidden="true">H</div>
        </div>
      </header>

      {error && (
        <div className="admin-alert" role="alert">
          <span>{error}</span>
          <button type="button" onClick={() => setError('')}>Dismiss</button>
        </div>
      )}

      <div className="admin-stats">
        <Stat label="Listings to review" value={pendingProperties.length} detail="Waiting for verification" />
        <Stat label="Requests to review" value={pendingBookings.length} detail="Buyer bookings pending" />
        <Stat label="Unread notifications" value={notifications.filter((item) => !item.read_at).length} detail="Recent activity" />
      </div>

      <nav className="admin-tabs" aria-label="Admin review sections">
        <TabButton active={tab === 'properties'} count={pendingProperties.length} onClick={() => setTab('properties')}>
          Properties
        </TabButton>
        <TabButton active={tab === 'bookings'} count={pendingBookings.length} onClick={() => setTab('bookings')}>
          Bookings
        </TabButton>
        <TabButton active={tab === 'notifications'} count={notifications.length} onClick={() => setTab('notifications')}>
          Notifications
        </TabButton>
      </nav>

      {loading ? (
        <div className="admin-loading"><span className="admin-spinner" /> Loading your review queue...</div>
      ) : tab === 'properties' ? (
        pendingProperties.length ? (
          <div className="admin-review-list">
            {pendingProperties.map((property) => (
              <article className="admin-review-card" key={property.id}>
                <div className="admin-card-heading">
                  <div>
                    <p className="admin-kicker">PROPERTY · {property.property_code} · #{property.id}</p>
                    <h2>{property.title}</h2>
                    <p className="admin-muted">{property.address}, {property.city}</p>
                  </div>
                  <span className="admin-status">Pending review</span>
                </div>
                <div className="admin-property-facts">
                  <span>{property.property_type}</span>
                  <span>{property.area} {property.area_unit}</span>
                  <strong>${Number(property.price).toLocaleString()}</strong>
                </div>
                <p className="admin-description">{property.description}</p>
                <div className="admin-submission">
                  Submitted by <strong>{property.seller?.first_name || property.seller?.username}</strong>
                  <span>{property.seller?.email}</span>
                </div>
                {property.media?.length > 0 && (
                  <div className="admin-media">
                    {property.media.map((item) => (
                      <AdminMediaItem key={item.id} item={item} propertyTitle={property.title} />
                    ))}
                  </div>
                )}
                <label className="admin-reason">
                  Rejection note <span>Optional</span>
                  <input
                    placeholder="Explain what needs to be corrected"
                    value={reason[property.id] || ''}
                    onChange={(event) => setReason({ ...reason, [property.id]: event.target.value })}
                  />
                </label>
                <div className="admin-actions">
                  <button className="admin-button admin-button-primary" type="button" onClick={() => review('properties', property.id, 'approved')}>
                    Approve listing
                  </button>
                  <button className="admin-button admin-button-danger" type="button" onClick={() => review('properties', property.id, 'rejected')}>
                    Reject
                  </button>
                </div>
              </article>
            ))}
          </div>
        ) : <EmptyState title="All property submissions are reviewed" />
      ) : tab === 'bookings' ? (
        pendingBookings.length ? (
          <div className="admin-review-list">
            {pendingBookings.map((booking) => (
              <article className="admin-review-card" key={booking.id}>
                <div className="admin-card-heading">
                  <div>
                    <p className="admin-kicker">BOOKING REQUEST · #{booking.id}</p>
                    <h2>{booking.property.title}</h2>
                    <p className="admin-muted">{booking.property.city} · Submitted {new Date(booking.created_at).toLocaleString()}</p>
                  </div>
                  <span className="admin-status">Pending review</span>
                </div>
                <div className="admin-parties">
                  <Party label="Buyer" user={booking.buyer} />
                  <Party label="Seller" user={booking.property.seller} />
                </div>
                <p className="admin-description">{booking.message || 'No note provided by buyer.'}</p>
                <div className="admin-actions">
                  <button className="admin-button admin-button-primary" type="button" onClick={() => review('bookings', booking.id, 'approved')}>
                    Approve request
                  </button>
                  <button className="admin-button admin-button-danger" type="button" onClick={() => review('bookings', booking.id, 'rejected')}>
                    Reject
                  </button>
                </div>
              </article>
            ))}
          </div>
        ) : <EmptyState title="No booking requests awaiting review" />
      ) : (
        notifications.length ? (
          <div className="admin-notifications">
            {notifications.map((item) => (
              <article className={`admin-notification ${item.read_at ? 'is-read' : ''}`} key={item.id}>
                <span className="admin-notification-dot" aria-hidden="true" />
                <div className="admin-notification-copy">
                  <p>{item.message}</p>
                  <time>{new Date(item.created_at).toLocaleString()}</time>
                </div>
                {!item.read_at && (
                  <button className="admin-text-button" type="button" onClick={() => markRead(item.id)}>
                    Mark read
                  </button>
                )}
              </article>
            ))}
          </div>
        ) : <EmptyState title="No notifications yet" />
      )}
    </section>
  );
}

function Stat({ label, value, detail }) {
  return (
    <article className="admin-stat">
      <span className="admin-stat-icon" aria-hidden="true">{label === 'Listings to review' ? '⌂' : label === 'Requests to review' ? '↗' : '○'}</span>
      <span className="admin-stat-label">{label}</span>
      <strong>{value}</strong>
      <small>{detail}</small>
    </article>
  );
}

function TabButton({ active, count, onClick, children }) {
  return (
    <button className={`admin-tab ${active ? 'is-active' : ''}`} onClick={onClick} type="button" aria-pressed={active}>
      {children}<span>{count}</span>
    </button>
  );
}

function Party({ label, user }) {
  return (
    <div className="admin-party">
      <span className="admin-party-label">{label}</span>
      <strong>{user?.first_name || user?.username}</strong>
      <span>{user?.email}</span>
      {user?.phone && <span>{user.phone}</span>}
    </div>
  );
}

function EmptyState({ title }) {
  return (
    <div className="admin-empty">
      <span aria-hidden="true">✓</span>
      <h2>{title}</h2>
      <p>New items will appear here as they are submitted.</p>
    </div>
  );
}

function AdminMediaItem({ item, propertyTitle }) {
  const [url, setUrl] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    let objectUrl = '';
    apiBlob(item.url)
      .then((blob) => {
        objectUrl = URL.createObjectURL(blob);
        if (active) {
          setUrl(objectUrl);
        } else {
          URL.revokeObjectURL(objectUrl);
        }
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [item.url]);

  if (error) {
    return <span className="admin-media-error" role="status">Unable to load media: {error}</span>;
  }
  if (!url) {
    return <span className="admin-media-loading" role="status">Loading media...</span>;
  }
  if (item.media_type === 'image') {
    return (
      <a href={url} target="_blank" rel="noreferrer" aria-label="Open listing photo">
        <img src={url} alt={`${propertyTitle} evidence`} />
      </a>
    );
  }
  return (
    <a className="admin-document" href={url} download={item.file_name}>
      View document <span aria-hidden="true">↗</span>
    </a>
  );
}

export default AdminDashboard;
