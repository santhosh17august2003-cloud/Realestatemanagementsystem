import { useEffect, useState } from 'react';
import { useApp } from '../AppContext';
import { api, apiBlob } from '../api';
import RazorpayCheckoutButton from '../components/RazorpayCheckoutButton';
import ImageGallery from '../components/ImageGallery';

function SellerDashboard() {
  const { navigate } = useApp();
  const [properties, setProperties] = useState([]);
  const [bookings, setBookings] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [enquiries, setEnquiries] = useState([]);
  const [siteVisits, setSiteVisits] = useState([]);
  const [plans, setPlans] = useState([]);
  const [payments, setPayments] = useState([]);
  const [transactions, setTransactions] = useState([]);
  const [profile, setProfile] = useState(null);
  const [bond, setBond] = useState(null);
  const [bondSignature, setBondSignature] = useState(null);
  const [hasReadBond, setHasReadBond] = useState(false);
  const [profileFiles, setProfileFiles] = useState([]);
  const [loading, setLoading] = useState(true);
  const [markingSoldId, setMarkingSoldId] = useState(null);
  const [error, setError] = useState('');
  const [activeTab, setActiveTab] = useState(() => (
    ['verification', 'bond'].includes(new URLSearchParams(window.location.search).get('tab'))
      ? new URLSearchParams(window.location.search).get('tab')
      : 'listings'
  ));

  const load = () => Promise.all([
    api('/properties/mine/'),
    api('/bookings/'),
    api('/notifications/'),
    api('/enquiries/'),
    api('/site-visits/'),
    api('/plans/'),
    api('/payments/'),
    api('/seller/profile/'),
    api('/seller/bond/'),
    api('/transactions/'),
  ]).then(([listings, approvedBookings, messages, sellerEnquiries, visits, availablePlans, paymentHistory, sellerProfile, sellerBond, sales]) => {
    setProperties(listings);
    setBookings(approvedBookings);
    setNotifications(messages);
    setEnquiries(sellerEnquiries);
    setSiteVisits(visits);
    setPlans(availablePlans);
    setPayments(paymentHistory);
    setProfile(sellerProfile);
    setBond(sellerBond);
    if (['required', 'rejected'].includes(sellerBond.status)) setActiveTab('bond');
    setTransactions(sales);
  }).catch((requestError) => setError(requestError.message)).finally(() => setLoading(false));
  useEffect(() => { load(); }, []);

  useEffect(() => {
    const checkBondReminders = async () => {
      try {
        const result = await api('/seller/bond/reminders/due/', { method: 'POST' });
        if (result.sent) setNotifications(await api('/notifications/'));
      } catch (requestError) { setError(requestError.message); }
    };
    checkBondReminders();
    const reminderTimer = window.setInterval(checkBondReminders, 60 * 60 * 1000);
    return () => window.clearInterval(reminderTimer);
  }, []);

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
    const saleAmount = window.prompt(
      `Enter your agreed seller amount before the ${bond?.commission_rate_percent || 1}% commission for ${property.title} (INR):`,
      String(property.price || ''),
    );
    if (saleAmount === null) return;
    setError('');
    setMarkingSoldId(property.id);
    try {
      await api(`/properties/${property.id}/mark-sold/`, {
        method: 'POST',
        body: { sale_amount: saleAmount },
      });
      await load();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setMarkingSoldId(null);
    }
  };

  const markEnquiryContacted = async (enquiry) => {
    try {
      await api(`/enquiries/${enquiry.id}/mark-contacted/`, { method: 'POST' });
      await load();
    } catch (requestError) { setError(requestError.message); }
  };

  const reviewVisit = async (visit, status) => {
    const note = status === 'rejected' ? window.prompt('Add a short reason for declining this visit:') : '';
    if (status === 'rejected' && !note?.trim()) return;
    try {
      await api(`/site-visits/${visit.id}/review/`, { method: 'POST', body: { status, note: note || '' } });
      await load();
    } catch (requestError) { setError(requestError.message); }
  };

  const saveProfile = async (event) => {
    event.preventDefault();
    if (!profile) return;
    const needsVerificationDocuments = ['unverified', 'rejected'].includes(profile.verification_status);
    if (needsVerificationDocuments && !profileFiles.length) {
      setError('Upload at least one identity document to send your seller verification request to admin.');
      return;
    }
    const form = new FormData();
    ['phone', 'seller_type', 'organization_name', 'business_address'].forEach((key) => form.append(key, profile[key] || ''));
    profileFiles.forEach((file) => form.append('uploaded_files', file));
    try {
      const updated = await api('/seller/profile/', { method: 'PATCH', body: form });
      setProfile(updated);
      setProfileFiles([]);
      setError('');
    } catch (requestError) { setError(requestError.message); }
  };

  const submitBond = async (event) => {
    event.preventDefault();
    if (!hasReadBond) {
      setError('Read the commission agreement and confirm that you agree before uploading your signature.');
      return;
    }
    if (!bondSignature) {
      setError('Upload a PNG or JPG signature image to sign the commission agreement.');
      return;
    }
    const form = new FormData();
    form.append('has_read_agreed', 'true');
    form.append('signature_image', bondSignature);
    try {
      const updated = await api('/seller/bond/', { method: 'POST', body: form });
      setBond(updated);
      setBondSignature(null);
      setError('');
      await load();
    } catch (requestError) { setError(requestError.message); }
  };

  const downloadBond = async () => {
    try {
      const blob = await apiBlob('/seller/bond/document/');
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `Haven-commission-bond-${bond?.id || ''}.pdf`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (requestError) { setError(requestError.message); }
  };

  const tabs = [
    { id: 'bond', label: 'Commission bond', count: bond?.status === 'pending' ? 'Review' : '', icon: '✎' },
    { id: 'listings', label: 'Listings', count: properties.length, icon: '⌂' },
    { id: 'buyers', label: 'Buyer contacts', count: bookings.length, icon: '♙' },
    { id: 'enquiries', label: 'Enquiries', count: enquiries.length, icon: '✉' },
    { id: 'visits', label: 'Site visits', count: siteVisits.length, icon: '◷' },
    { id: 'payments', label: 'Payments', count: payments.length, icon: '₹' },
    { id: 'updates', label: 'Updates', count: notifications.filter((item) => !item.read_at).length, icon: '◉' },
    { id: 'verification', label: 'Verification', count: profile?.verification_status === 'pending' ? 'Review' : '', icon: '✓' },
    { id: 'sales', label: 'Sales & payouts', count: transactions.length, icon: '↗' },
  ];

  return (
    <section className="dashboard-page">
      <div className="dashboard-heading">
        <div><p className="eyebrow">SELLER WORKSPACE</p><h1>Your property listings</h1><p className="muted">Create and manage listings submitted under your account.</p></div>
        <div className="dashboard-heading-actions"><button className="outline-button" type="button" onClick={() => navigate('/seller/premium')}>Payments & promotions</button><button className="primary-button compact-button" type="button" disabled={bond?.status !== 'accepted'} title={bond?.status === 'accepted' ? '' : 'Get your signed commission bond accepted before listing'} onClick={() => navigate('/seller/new')}>＋ Add a property</button></div>
      </div>
      {error && <div className="alert error">{error}<button className="text-button" type="button" onClick={() => { setError(''); setLoading(true); load(); }}>Retry</button></div>}
      {loading ? <p className="notice">Loading your listings...</p> : (
        <>
          <div className="stat-grid">
            <Stat label="Your listings" value={properties.length} />
            <Stat label="Under review" value={properties.filter((item) => item.status === 'pending').length} />
            <Stat label="Approved requests" value={bookings.length} />
          </div>
          <nav className="seller-workspace-tabs" role="tablist" aria-label="Seller dashboard sections">
            {tabs.map((item) => <button key={item.id} id={`seller-tab-${item.id}`} className={`seller-workspace-tab seller-tab-${item.id} ${activeTab === item.id ? 'is-active' : ''}`} type="button" role="tab" aria-selected={activeTab === item.id} aria-controls={`seller-panel-${item.id}`} onClick={() => setActiveTab(item.id)}>
              <span className="seller-tab-icon" aria-hidden="true">{item.icon}</span><span>{item.label}</span>{item.count !== '' && <span className="seller-tab-count">{item.count}</span>}
            </button>)}
          </nav>
          {activeTab === 'bond' && <div className="seller-tab-panel" id="seller-panel-bond" role="tabpanel" aria-labelledby="seller-tab-bond">
            <div className="dashboard-section-title spaced-title"><div><p className="eyebrow">REQUIRED SELLER AGREEMENT</p><h2>Commission bond</h2></div><span className={`status-pill status-${bond?.status || 'required'}`}>{bond?.status || 'required'}</span></div>
            <section className="seller-bond-terms" aria-labelledby="seller-bond-terms-title">
              <h3 id="seller-bond-terms-title">Please read the full agreement before signing</h3>
              <p><strong>Commission rate:</strong> {bond?.commission_rate_percent}% added to your agreed seller amount to calculate the buyer total.</p>
              <p><strong>When it applies:</strong> This commission applies to each property sale facilitated through Haven and confirmed as completed.</p>
              <p><strong>How it is calculated:</strong> Haven calculates the commission from your agreed seller amount and adds it to the buyer total. Your seller net proceeds equal your agreed seller amount.</p>
              <p><strong>When payment is due:</strong> No commission is due before a Haven-facilitated sale is completed. At completion, the commission is recorded separately from your seller proceeds.</p>
              <p><strong>Rate changes:</strong> This agreed rate is fixed on your signed bond. Any changed rate requires a new signed agreement accepted by the administrator.</p>
              <p>By signing, you confirm that you have read and agree to these commission and payment terms, and that the signature image you upload is yours.</p>
            </section>
            {bond?.review_note && <p className="rejection-reason">Admin note: {bond.review_note}</p>}
            {bond?.status === 'accepted' ? <div className="seller-bond-accepted"><p>Your signed commission bond has been accepted. View and download the approved agreement below.</p><button className="primary-button compact-button" type="button" onClick={downloadBond}>View / download accepted bond (PDF)</button></div> : bond?.status === 'pending' ? <p className="notice">Your signed agreement was sent to the admin for review. Listing submission stays locked until it is accepted.</p> : <form className="form-card property-form" onSubmit={submitBond}>
              <label className="seller-bond-consent"><input type="checkbox" required checked={hasReadBond} onChange={(event) => { setHasReadBond(event.target.checked); if (!event.target.checked) setBondSignature(null); }} />I have read and agree to the commission and payment terms above.</label>
              {hasReadBond ? <>
                <p className="notice">Now upload your signature image to submit the agreement. Admin acceptance is required before you can submit a new property listing.</p>
                <label>Signature image (PNG or JPG, max 2 MB)<input type="file" accept="image/png,image/jpeg,.png,.jpg,.jpeg" required onChange={(event) => setBondSignature(event.target.files?.[0] || null)} /></label>
                {bondSignature && <p className="muted">Selected signature: {bondSignature.name}</p>}
                <button className="primary-button compact-button" type="submit">Sign and submit commission bond</button>
              </> : <p className="muted">After reading the agreement, select the checkbox to unlock signature upload.</p>}
            </form>}
          </div>}
          {activeTab === 'verification' && <div className="seller-tab-panel" id="seller-panel-verification" role="tabpanel" aria-labelledby="seller-tab-verification">{profile ? <><div className="dashboard-section-title spaced-title"><div><p className="eyebrow">SELLER IDENTITY</p><h2>Verification profile</h2></div><span className={`status-pill status-${profile.verification_status}`}>{profile.verification_status}</span></div>
            {profile.verification_notes && <p className="rejection-reason">{profile.verification_notes}</p>}
            {['unverified', 'rejected'].includes(profile.verification_status) && <p className="notice">Upload at least one identity document and submit this form. Your request will then appear in the admin dashboard under Seller verification.</p>}
            <form className="form-card property-form" onSubmit={saveProfile}>
              <div className="form-grid">
                <label>Phone<input value={profile.phone || ''} onChange={(event) => setProfile({ ...profile, phone: event.target.value })} /></label>
                <label>Seller type<select value={profile.seller_type} onChange={(event) => setProfile({ ...profile, seller_type: event.target.value })}><option value="individual">Individual</option><option value="agency">Agent / agency</option><option value="developer">Builder / developer</option></select></label>
                <label>Organization name<input value={profile.organization_name || ''} onChange={(event) => setProfile({ ...profile, organization_name: event.target.value })} /></label>
                <label>Business address<input value={profile.business_address || ''} onChange={(event) => setProfile({ ...profile, business_address: event.target.value })} /></label>
              </div>
              <label>Identity documents (PDF, JPG, PNG; up to 5 MB each){['unverified', 'rejected'].includes(profile.verification_status) && ' · at least one required'}<input type="file" accept=".pdf,.jpg,.jpeg,.png" multiple required={['unverified', 'rejected'].includes(profile.verification_status)} onChange={(event) => setProfileFiles(Array.from(event.target.files || []))} /></label>
              {profile.documents?.length > 0 && <p className="muted">Submitted documents: {profile.documents.map((doc) => doc.file_name).join(', ')}</p>}
              <button className="outline-button" type="submit">{['unverified', 'rejected'].includes(profile.verification_status) ? 'Submit seller verification request' : 'Save profile and submit for review'}</button>
            </form>
          </> : <p className="notice">Seller verification details are not available right now.</p>}</div>}
          {activeTab === 'listings' && <div className="seller-tab-panel" id="seller-panel-listings" role="tabpanel" aria-labelledby="seller-tab-listings"><div className="dashboard-section-title"><h2>Listings</h2><span className="muted">Only you can manage your submitted properties.</span></div>
          {properties.length ? <PaginatedTable rows={properties} rowKey={(property) => property.id} columns={[
            { label: 'Property & photos', render: (property) => <div className="seller-table-property"><div><strong>{property.title}</strong><small>{property.property_code}</small>{property.rejection_reason && <small className="rejection-reason">{property.rejection_reason}</small>}<ImageGallery photos={property.media?.filter((media) => media.media_type === 'image') || []} title={property.title} compact /></div></div> },
            { label: 'Location', render: (property) => property.locality ? `${property.locality}, ${property.city}` : property.city },
            { label: 'Price', render: (property) => `₹${Number(property.price).toLocaleString('en-IN')}` },
            { label: 'Status', render: (property) => <span className={`status-pill status-${property.status}`}>{property.status}</span> },
            { label: 'Listing fee', render: (property) => property.listing_fee_paid ? 'Paid / not required' : 'Payment due' },
            { label: 'Actions', render: (property) => <div className="seller-table-actions">
              {property.status !== 'approved' && !property.listing_fee_paid && plans.filter((plan) => plan.plan_type === 'listing').map((plan) => <RazorpayCheckoutButton key={plan.id} plan={plan} propertyId={property.id} onSuccess={load} label={`Pay ₹${Number(plan.amount).toLocaleString('en-IN')}`} />)}
              {property.status === 'approved' && plans.filter((plan) => plan.plan_type === 'featured').map((plan) => <RazorpayCheckoutButton key={plan.id} plan={plan} propertyId={property.id} onSuccess={load} label={`Feature · ₹${Number(plan.amount).toLocaleString('en-IN')}`} />)}
              {property.status === 'approved' && <button className="outline-button" type="button" disabled={markingSoldId === property.id} onClick={() => markAsSold(property)}>{markingSoldId === property.id ? 'Updating…' : 'Mark as sold'}</button>}
              {property.status === 'sold' && <button className="outline-button" type="button" disabled>Marked as sold</button>}
              {property.status === 'rented' && <button className="outline-button" type="button" disabled>Marked as rented</button>}
              {property.status !== 'approved' && property.status !== 'sold' && property.status !== 'rented' && <button className="outline-button" type="button" onClick={() => navigate(`/seller/edit/${property.id}`)}>Edit</button>}
              {property.status !== 'approved' && property.status !== 'sold' && property.status !== 'rented' && <button className="text-button danger-text" type="button" onClick={() => removeProperty(property)}>Remove</button>}
            </div> },
          ]} /> : <div className="empty-state"><span className="empty-icon">⌂</span><h3>Start with your first listing</h3><p>Share the details and documents for a property you own.</p></div>}</div>}

          {activeTab === 'buyers' && <div className="seller-tab-panel" id="seller-panel-buyers" role="tabpanel" aria-labelledby="seller-tab-buyers"><div className="dashboard-section-title spaced-title"><div><p className="eyebrow">APPROVED REQUESTS</p><h2>Buyer contacts</h2></div><span className="muted">Contact details are shown only after admin approval.</span></div>
          <PaginatedTable rows={bookings} rowKey={(booking) => booking.id} emptyMessage="Approved buyer requests will appear here." columns={[
            { label: 'Property', render: (booking) => booking.property.title },
            { label: 'Buyer', render: (booking) => <ContactDetails contact={booking.buyer_contact} fallback="Contact details are unavailable." /> },
            { label: 'Approved', render: (booking) => new Date(booking.reviewed_at || booking.created_at).toLocaleDateString() },
            { label: 'Request note', render: (booking) => booking.message || 'No note from buyer.' },
          ]} /></div>}

          {activeTab === 'enquiries' && <div className="seller-tab-panel" id="seller-panel-enquiries" role="tabpanel" aria-labelledby="seller-tab-enquiries"><div className="dashboard-section-title spaced-title"><div><p className="eyebrow">BUYER ACTIVITY</p><h2>Enquiries</h2></div></div>
          <PaginatedTable rows={enquiries} rowKey={(item) => item.id} emptyMessage="No enquiries yet." columns={[
            { label: 'Property', render: (item) => item.property.title },
            { label: 'Buyer', render: (item) => <ContactDetails contact={item.buyer_contact} fallback={item.buyer?.username || 'Buyer'} /> },
            { label: 'Received', render: (item) => new Date(item.created_at).toLocaleDateString() },
            { label: 'Message', render: (item) => item.message },
            { label: 'Status', render: (item) => <span className={`status-pill status-${item.status}`}>{item.status}</span> },
            { label: 'Action', render: (item) => item.status === 'new' ? <button className="outline-button" type="button" onClick={() => markEnquiryContacted(item)}>Mark contacted</button> : '—' },
          ]} /></div>}

          {activeTab === 'visits' && <div className="seller-tab-panel" id="seller-panel-visits" role="tabpanel" aria-labelledby="seller-tab-visits"><div className="dashboard-section-title spaced-title"><div><p className="eyebrow">SCHEDULING</p><h2>Site visit requests</h2></div></div>
          <PaginatedTable rows={siteVisits} rowKey={(visit) => visit.id} emptyMessage="No visit requests yet." columns={[
            { label: 'Property', render: (visit) => visit.property.title },
            { label: 'Buyer', render: (visit) => <ContactDetails contact={visit.buyer_contact} fallback={visit.buyer?.username || 'Buyer'} /> },
            { label: 'Requested for', render: (visit) => new Date(visit.requested_for).toLocaleString() },
            { label: 'Note', render: (visit) => visit.message || '—' },
            { label: 'Status', render: (visit) => <span className={`status-pill status-${visit.status}`}>{visit.status}</span> },
            { label: 'Action', render: (visit) => visit.status === 'pending' ? <div className="seller-table-actions"><button className="outline-button" type="button" onClick={() => reviewVisit(visit, 'approved')}>Approve</button><button className="text-button danger-text" type="button" onClick={() => reviewVisit(visit, 'rejected')}>Decline</button></div> : visit.review_note || '—' },
          ]} /></div>}

          {activeTab === 'payments' && <div className="seller-tab-panel" id="seller-panel-payments" role="tabpanel" aria-labelledby="seller-tab-payments"><div className="dashboard-section-title spaced-title"><div><p className="eyebrow">BILLING</p><h2>Payment history</h2></div><button className="text-button" type="button" onClick={() => navigate('/seller/premium')}>Open payment center</button></div>
          <PaginatedTable rows={payments} rowKey={(payment) => payment.id} emptyMessage="Payment history will appear here after checkout." columns={[
            { label: 'Invoice', render: (payment) => payment.invoice_number || '—' },
            { label: 'Plan', render: (payment) => payment.plan?.name || 'Marketplace payment' },
            { label: 'Property', render: (payment) => payment.property ? `${payment.property.property_code} · ${payment.property.title}` : '—' },
            { label: 'Buyer', render: (payment) => <PaymentParty person={payment.buyer} /> },
            { label: 'Seller', render: (payment) => <PaymentParty person={payment.seller} /> },
            { label: 'Date', render: (payment) => new Date(payment.paid_at || payment.created_at).toLocaleString() },
            { label: 'Amount', render: (payment) => `₹${Number(payment.amount).toLocaleString('en-IN')}` },
            { label: 'Status', render: (payment) => <span className={`status-pill status-${payment.status}`}>{payment.status}</span> },
            { label: 'Invoice', render: (payment) => payment.invoice_number || '—' },
          ]} /></div>}

          {activeTab === 'sales' && <div className="seller-tab-panel" id="seller-panel-sales" role="tabpanel" aria-labelledby="seller-tab-sales"><div className="dashboard-section-title spaced-title"><div><p className="eyebrow">SALE SETTLEMENT</p><h2>Your sale proceeds</h2></div><span className="muted">Your agreed amount plus commission is shown as the buyer total; your agreed amount is tracked as your net proceeds.</span></div>
          <PaginatedTable rows={transactions} rowKey={(item) => item.id} emptyMessage="Completed sale details and payouts will appear here." columns={[
            { label: 'Property', render: (item) => item.booking?.property?.title || 'Property' },
            { label: 'Buyer', render: (item) => <ContactDetails contact={item.booking?.buyer_contact} fallback={item.booking?.buyer?.username || 'Buyer'} /> },
            { label: 'Seller', render: (item) => item.booking?.property?.seller?.first_name || item.booking?.property?.seller?.username || '—' },
            { label: 'Buyer total', render: (item) => item.agreed_amount ? `₹${Number(item.agreed_amount).toLocaleString('en-IN')}` : 'In progress' },
            { label: 'Commission', render: (item) => item.commission_amount !== null ? `${item.commission_rate}% · ₹${Number(item.commission_amount).toLocaleString('en-IN')}` : '—' },
            { label: 'Your net', render: (item) => item.seller_net_amount !== null ? `₹${Number(item.seller_net_amount).toLocaleString('en-IN')}` : '—' },
            { label: 'Payout', render: (item) => item.seller_payout_status ? <span className={`status-pill status-${item.seller_payout_status}`}>{item.seller_payout_status}</span> : item.status },
          ]} /></div>}

          {activeTab === 'updates' && <div className="seller-tab-panel" id="seller-panel-updates" role="tabpanel" aria-labelledby="seller-tab-updates"><div className="dashboard-section-title spaced-title"><div><p className="eyebrow">ACTIVITY</p><h2>Recent updates</h2></div></div>
          <PaginatedTable rows={notifications} rowKey={(item) => item.id} emptyMessage="No recent updates." columns={[
            { label: 'Date', render: (item) => new Date(item.created_at).toLocaleString() },
            { label: 'Update', render: (item) => item.message },
            { label: 'Status', render: (item) => item.read_at ? 'Read' : 'New' },
          ]} /></div>}
        </>
      )}
    </section>
  );
}

function Stat({ label, value }) {
  return <div className="stat-card"><span className="muted">{label}</span><strong>{value}</strong></div>;
}

function ContactDetails({ contact, fallback }) {
  if (!contact) return <span className="muted">{fallback}</span>;
  return <div className="seller-table-contact">
    <strong>{contact.name}</strong>
    {contact.email && <a href={`mailto:${contact.email}`}>{contact.email}</a>}
    {contact.phone && <a href={`tel:${contact.phone}`}>{contact.phone}</a>}
  </div>;
}

function PaymentParty({ person }) {
  if (!person) return <span className="muted">—</span>;
  const name = [person.first_name, person.last_name].filter(Boolean).join(' ') || person.username;
  return <div className="seller-table-contact"><strong>{name}</strong>{person.email && <span>{person.email}</span>}{person.phone && <span>{person.phone}</span>}</div>;
}

function PaginatedTable({ rows, columns, rowKey, emptyMessage }) {
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(5);
  const pageCount = Math.max(1, Math.ceil(rows.length / pageSize));
  const safePage = Math.min(page, pageCount);
  const start = (safePage - 1) * pageSize;
  const visibleRows = rows.slice(start, start + pageSize);

  useEffect(() => {
    setPage((current) => Math.min(current, pageCount));
  }, [pageCount]);

  return (
    <div className="seller-table-card">
      <div className="seller-table-scroll">
        <table className="seller-data-table">
          <thead><tr>{columns.map((column) => <th scope="col" key={column.label}>{column.label}</th>)}</tr></thead>
          <tbody>
            {visibleRows.length ? visibleRows.map((row, index) => (
              <tr key={rowKey ? rowKey(row) : start + index}>
                {columns.map((column) => <td key={column.label}>{column.render(row)}</td>)}
              </tr>
            )) : <tr><td className="seller-table-empty" colSpan={columns.length}>{emptyMessage}</td></tr>}
          </tbody>
        </table>
      </div>
      <div className="seller-table-pagination">
        <span className="seller-table-count">{rows.length ? `Showing ${start + 1}–${Math.min(start + pageSize, rows.length)} of ${rows.length}` : '0 records'}</span>
        <label className="seller-page-size">Rows
          <select value={pageSize} onChange={(event) => { setPageSize(Number(event.target.value)); setPage(1); }}>
            <option value={5}>5</option><option value={10}>10</option><option value={20}>20</option>
          </select>
        </label>
        <div className="seller-page-controls">
          <button type="button" className="outline-button" disabled={safePage <= 1} onClick={() => setPage((current) => Math.max(1, current - 1))}>Previous</button>
          <span>Page {safePage} of {pageCount}</span>
          <button type="button" className="outline-button" disabled={safePage >= pageCount} onClick={() => setPage((current) => Math.min(pageCount, current + 1))}>Next</button>
        </div>
      </div>
    </div>
  );
}

export default SellerDashboard;
