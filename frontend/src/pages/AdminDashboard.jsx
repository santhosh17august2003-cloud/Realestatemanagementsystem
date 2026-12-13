import { useEffect, useState } from 'react';
import { api, apiBlob } from '../api';
import { useApp } from '../AppContext';
import PaginatedDataTable from '../components/PaginatedDataTable';
import './AdminDashboard.css';

function AdminDashboard() {
  const { navigate } = useApp();
  const [properties, setProperties] = useState([]);
  const [bookings, setBookings] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [sellers, setSellers] = useState([]);
  const [bonds, setBonds] = useState([]);
  const [report, setReport] = useState(null);
  const [transactions, setTransactions] = useState([]);
  const [paymentDateFrom, setPaymentDateFrom] = useState('');
  const [paymentDateTo, setPaymentDateTo] = useState('');
  const [saleAmounts, setSaleAmounts] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [tab, setTab] = useState(() => {
    const requestedTab = new URLSearchParams(window.location.search).get('tab');
    return ['properties', 'bookings', 'sellers', 'bonds', 'sales', 'payments', 'notifications'].includes(requestedTab)
      ? requestedTab
      : 'properties';
  });
  const [reason, setReason] = useState({});

  const load = async () => {
    setLoading(true);
    setError('');
    const results = await Promise.allSettled([
      api('/properties/'),
      api('/bookings/'),
      api('/notifications/'),
      api('/admin/sellers/?status=pending'),
      api('/admin/seller-bonds/'),
      api('/admin/reports/'),
      api('/transactions/'),
    ]);
    const setters = [setProperties, setBookings, setNotifications, setSellers, setBonds, setReport, setTransactions];
    const errors = [];

    results.forEach((result, index) => {
      if (result.status === 'fulfilled') {
        const data = result.value;
        if (index === 5) setters[index](data);
        else setters[index](Array.isArray(data) ? data : data?.results || []);
      } else {
        errors.push(result.reason.message);
      }
    });

    setError(errors.join(' · '));
    setLoading(false);
  };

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

  const reviewSeller = async (seller, status) => {
    const reason = status === 'rejected' ? window.prompt('Add a reason for declining this verification:') : '';
    if (status === 'rejected' && !reason?.trim()) return;
    try {
      await api(`/admin/sellers/${seller.id}/review/`, { method: 'POST', body: { status, reason: reason || '' } });
      await load();
    } catch (requestError) { setError(requestError.message); }
  };

  const reviewBond = async (bond, status) => {
    const reason = status === 'rejected' ? window.prompt('Add a reason for rejecting this signed commission bond:') : '';
    if (status === 'rejected' && !reason?.trim()) return;
    try {
      const updatedBond = await api(`/admin/seller-bonds/${bond.id}/review/`, {
        method: 'POST',
        body: { status, ...(reason ? { reason } : {}) },
      });
      setBonds((items) => items.map((item) => item.id === bond.id ? updatedBond : item));
    } catch (requestError) { setError(requestError.message); }
  };

  const downloadBond = async (bond) => {
    try {
      const file = await apiBlob(`/admin/seller-bonds/${bond.id}/document/`);
      const url = URL.createObjectURL(file);
      const link = document.createElement('a');
      link.href = url;
      link.download = `Haven-commission-bond-${bond.id}.pdf`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (requestError) { setError(requestError.message); }
  };

  const downloadReport = async () => {
    try {
      const file = await apiBlob('/admin/reports/?download=csv');
      const url = URL.createObjectURL(file);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'haven-marketplace-report.csv';
      link.click();
      URL.revokeObjectURL(url);
    } catch (requestError) { setError(requestError.message); }
  };

  const advanceSale = async (item) => {
    const nextStages = { interest: 'offer', offer: 'agreement', agreement: 'deposit', deposit: 'closing', closing: 'completed' };
    const nextStatus = nextStages[item.status];
    if (!nextStatus) return;
    const amount = saleAmounts[item.id] || item.agreed_amount || '';
    if (nextStatus === 'completed' && !amount) {
      setError('Enter the seller agreed amount before commission.');
      return;
    }
    setError('');
    try {
      await api(`/transactions/${item.id}/advance/`, {
        method: 'POST',
        body: { status: nextStatus, ...(amount ? { agreed_amount: amount } : {}) },
      });
      await load();
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  const markSellerPaid = async (commissionId) => {
    if (!window.confirm('Confirm that the seller net payout has been transferred?')) return;
    try {
      await api(`/admin/commissions/${commissionId}/seller-payout/`, { method: 'POST' });
      await load();
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  const pendingProperties = properties.filter((item) => item.status === 'pending');
  const pendingBookings = bookings.filter((item) => item.status === 'pending');
  const soldProperties = properties.filter((item) => item.status === 'sold');
  const commissionHistory = transactions
    .filter((item) => item.commission_id && item.commission_amount !== null && item.seller_payout_status !== 'waived')
    .filter((item) => {
      const paymentDate = new Date(item.completed_at || item.seller_paid_at || item.updated_at || item.created_at);
      const date = `${paymentDate.getFullYear()}-${String(paymentDate.getMonth() + 1).padStart(2, '0')}-${String(paymentDate.getDate()).padStart(2, '0')}`;
      return (!paymentDateFrom || date >= paymentDateFrom) && (!paymentDateTo || date <= paymentDateTo);
    })
    .sort((first, second) => new Date(second.completed_at || second.updated_at) - new Date(first.completed_at || first.updated_at));

  return (
    <section className="admin-page">
      <header className="admin-header">
        <div>
          <p className="admin-kicker">HAVEN · ADMINISTRATION</p>
          <h1>Review workspace</h1>
          <p className="admin-subtitle">Verify seller listings and manage buyer requests.</p>
        </div>
        <div className="admin-header-actions">
          <button className="admin-register-button" type="button" onClick={load} disabled={loading}>
            {loading ? 'Refreshing…' : 'Refresh requests'}
          </button>
          <button className="admin-register-button" type="button" onClick={() => navigate('/admin/approved-properties')}>Approved listings</button>
          <button className="admin-register-button" type="button" onClick={() => navigate('/admin/sold-properties')}>
            Sold properties <span className="admin-header-count">{soldProperties.length}</span>
          </button>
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
        <Stat label="Sold properties" value={soldProperties.length} detail="Confirmed by seller or admin" />
      </div>

      {report && <section className="admin-stats" aria-label="Commission and seller payout report">
        <Stat label="Total commission" value={Number(report.commission_total || 0).toLocaleString('en-IN')} detail="Commission recorded from completed sales (INR)" />
        <Stat label="Commission due" value={`₹${Number(report.commission_due).toLocaleString('en-IN')}`} detail="Commission pending seller payout settlement" />
        <Stat label="Commission settled" value={`₹${Number(report.commission_paid).toLocaleString('en-IN')}`} detail="Seller payout marked as sent" />
        <Stat label="Seller payouts due" value={`₹${Number(report.seller_payout_due || 0).toLocaleString('en-IN')}`} detail="Net proceeds awaiting transfer" />
        <button className="admin-register-button" type="button" onClick={downloadReport}>Export CSV report</button>
      </section>}

      <nav className="admin-tabs" aria-label="Admin review sections">
        <TabButton active={tab === 'properties'} count={pendingProperties.length} onClick={() => setTab('properties')}>
          Properties
        </TabButton>
        <TabButton active={tab === 'bookings'} count={pendingBookings.length} onClick={() => setTab('bookings')}>
          Bookings
        </TabButton>
        <TabButton active={tab === 'sellers'} count={sellers.length} onClick={() => setTab('sellers')}>
          Seller verification
        </TabButton>
        <TabButton active={tab === 'bonds'} count={bonds.filter((bond) => bond.status === 'pending').length} onClick={() => setTab('bonds')}>
          Seller bonds
        </TabButton>
        <TabButton active={tab === 'sales'} count={transactions.length} onClick={() => setTab('sales')}>
          Sales & payouts
        </TabButton>
        <TabButton active={tab === 'payments'} count={commissionHistory.length} onClick={() => setTab('payments')}>
          Payments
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
                  <span className="admin-status">{property.listing_fee_paid ? 'Pending review' : 'Awaiting listing payment'}</span>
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
                <div className="admin-property-facts"><span>Seller's listed price: ₹{Number(booking.property.price).toLocaleString('en-IN')}</span><strong>Buyer total including {Number(booking.property.commission_rate_percent || 1)}% commission: ₹{Number(booking.property.buyer_total_price ?? booking.property.price).toLocaleString('en-IN', { maximumFractionDigits: 2 })}</strong></div>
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
      ) : tab === 'sellers' ? (
        sellers.length ? <div className="admin-review-list">{sellers.map((seller) => (
          <article className="admin-review-card" key={seller.id}>
            <div className="admin-card-heading"><div><p className="admin-kicker">SELLER IDENTITY REVIEW</p><h2>{seller.user?.first_name || seller.user?.username}</h2><p className="admin-muted">{seller.user?.email} · {seller.phone || 'No phone'} · {seller.seller_type}</p></div><span className="admin-status">Pending verification</span></div>
            <p>{seller.organization_name || 'Individual seller'} · {seller.business_address || 'No business address provided'}</p>
            <div className="admin-media">{seller.documents?.map((doc) => <AdminMediaItem key={doc.id} item={doc} propertyTitle="Seller verification document" />)}</div>
            <div className="admin-actions"><button className="admin-button admin-button-primary" type="button" onClick={() => reviewSeller(seller, 'verified')}>Verify seller</button><button className="admin-button admin-button-danger" type="button" onClick={() => reviewSeller(seller, 'rejected')}>Reject verification</button></div>
          </article>
        ))}</div> : <EmptyState title="No seller verifications awaiting review" description="A seller request appears here after they submit at least one identity document." />
      ) : tab === 'bonds' ? (
        bonds.length ? <div className="admin-review-list">{bonds.map((bond) => <article className="admin-review-card" key={bond.id}>
          <div className="admin-card-heading"><div><p className="admin-kicker">SIGNED COMMISSION BOND · HAVEN-BOND-{String(bond.id).padStart(6, '0')}</p><h2>{bond.seller?.first_name || bond.seller?.username}</h2><p className="admin-muted">{bond.seller?.email} · Submitted {new Date(bond.submitted_at).toLocaleString()}</p></div><span className="admin-status">{bond.status}</span></div>
          <div className="admin-property-facts"><strong>Agreed commission: {bond.commission_rate_percent}% added to seller amount on each completed Haven-facilitated sale</strong><span>Seller read and agreed: {bond.terms_accepted_at ? new Date(bond.terms_accepted_at).toLocaleString() : 'Not recorded'}</span><span>Signature: {bond.signature_file_name}</span></div>
          <div className="admin-actions"><button className="admin-button" type="button" onClick={() => downloadBond(bond)}>{bond.status === 'accepted' ? 'Download accepted bond PDF' : 'Download signed bond PDF'}</button>{bond.status === 'pending' && <><button className="admin-button admin-button-primary" type="button" onClick={() => reviewBond(bond, 'accepted')}>Accept bond</button><button className="admin-button admin-button-danger" type="button" onClick={() => reviewBond(bond, 'rejected')}>Reject bond</button></>}</div>
        </article>)}</div> : <EmptyState title="No seller bonds awaiting review" description="Signed commission bonds will appear here as soon as sellers submit them." />
      ) : tab === 'payments' ? (
        <section className="admin-review-card admin-payment-register">
          <div className="admin-card-heading"><div><p className="admin-kicker">SALE COMMISSIONS & PAYOUTS</p><h2>All seller payment history</h2></div><button className="admin-register-button" type="button" onClick={load} disabled={loading}>Refresh history</button></div>
          <div className="admin-payment-filters">
            <label>From sale date<input type="date" value={paymentDateFrom} onChange={(event) => setPaymentDateFrom(event.target.value)} /></label>
            <label>To sale date<input type="date" value={paymentDateTo} onChange={(event) => setPaymentDateTo(event.target.value)} /></label>
            {(paymentDateFrom || paymentDateTo) && <button className="admin-register-button" type="button" onClick={() => { setPaymentDateFrom(''); setPaymentDateTo(''); }}>Clear dates</button>}
          </div>
          <PaginatedDataTable rows={commissionHistory} emptyMessage="No seller commission or payout records for this date range." columns={[
            { label: 'Sale date', render: (item) => new Date(item.completed_at || item.updated_at || item.created_at).toLocaleDateString() },
            { label: 'Property', render: (item) => <><strong>{item.booking?.property?.property_code} - {item.booking?.property?.title}</strong><span className="admin-property-secondary">{item.booking?.property?.city}</span></> },
            { label: 'Seller', render: (item) => <PaymentParty person={item.booking?.property?.seller} /> },
            { label: 'Buyer', render: (item) => <PaymentParty person={item.booking?.buyer} /> },
            { label: 'Buyer total', render: (item) => 'INR ' + Number(item.agreed_amount || 0).toLocaleString('en-IN') },
            { label: 'Commission', render: (item) => item.commission_rate + '% - INR ' + Number(item.commission_amount || 0).toLocaleString('en-IN') },
            { label: 'Seller net', render: (item) => 'INR ' + Number(item.seller_net_amount || 0).toLocaleString('en-IN') },
            { label: 'Payout status', render: (item) => <>{item.seller_payout_status || 'due'}{item.seller_paid_at && <span className="admin-property-secondary">{new Date(item.seller_paid_at).toLocaleDateString()}</span>}</> },
            { label: 'Action', render: (item) => item.seller_payout_status === 'due' ? <button className="admin-button admin-button-primary" type="button" onClick={() => markSellerPaid(item.commission_id)}>Mark seller payout sent</button> : 'Paid' },
          ]} />
        </section>
      ) : tab === 'sales' ? (
        transactions.length ? <div className="admin-review-list">{transactions.map((item) => {
          const nextStage = { interest: 'offer', offer: 'agreement', agreement: 'deposit', deposit: 'closing', closing: 'completed' }[item.status];
          const property = item.booking?.property;
          return <article className="admin-review-card" key={item.id}>
            <div className="admin-card-heading"><div><p className="admin-kicker">SALE #{item.id} · {property?.property_code}</p><h2>{property?.title || 'Property transaction'}</h2><p className="admin-muted">{item.booking?.message === '[HAVEN_ADMIN_RECORDED_SALE]' ? 'Recorded by admin · ' : `Buyer: ${item.booking?.buyer?.username} · `}Seller: {property?.seller?.username}</p></div><span className="admin-status">{item.status}</span></div>
            <div className="admin-property-facts"><span>Buyer total: ₹{Number(item.agreed_amount || 0).toLocaleString('en-IN')}</span>{item.commission_amount !== null && <span>Platform commission added ({item.commission_rate}%): ₹{Number(item.commission_amount).toLocaleString('en-IN')}</span>}</div>
            {item.seller_net_amount !== null && <p className="admin-description">Seller net amount: <strong>₹{Number(item.seller_net_amount).toLocaleString('en-IN')}</strong> · Payout: {item.seller_payout_status}</p>}
            {!['completed', 'cancelled'].includes(item.status) ? <><label className="admin-reason">Seller agreed amount before commission (INR)<input type="number" min="1" step="0.01" value={saleAmounts[item.id] ?? item.agreed_amount ?? ''} onChange={(event) => setSaleAmounts({ ...saleAmounts, [item.id]: event.target.value })} /></label><div className="admin-actions"><button className="admin-button admin-button-primary" type="button" onClick={() => advanceSale(item)}>Advance to {nextStage}</button></div></> : item.status === 'cancelled' ? <p className="admin-muted">This transaction was cancelled.</p> : item.seller_payout_status === 'due' ? <div className="admin-actions"><button className="admin-button admin-button-primary" type="button" onClick={() => markSellerPaid(item.commission_id)}>Mark seller net payout sent</button></div> : <p className="admin-muted">Seller payout marked paid {item.seller_paid_at ? new Date(item.seller_paid_at).toLocaleString() : ''}</p>}
          </article>;
        })}</div> : <EmptyState title="No active sales" />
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

function PaymentParty({ person }) {
  if (!person) return <span className="muted">—</span>;
  const name = [person.first_name, person.last_name].filter(Boolean).join(' ') || person.username;
  return <div className="seller-table-contact"><strong>{name}</strong>{person.email && <span>{person.email}</span>}{person.phone && <span>{person.phone}</span>}</div>;
}

function EmptyState({ title, description = 'New items will appear here as they are submitted.' }) {
  return (
    <div className="admin-empty">
      <span aria-hidden="true">✓</span>
      <h2>{title}</h2>
      <p>{description}</p>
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
