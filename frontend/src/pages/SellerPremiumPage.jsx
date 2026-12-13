import { useCallback, useEffect, useState } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';
import PaginatedDataTable from '../components/PaginatedDataTable';
import './SellerPremiumPage.css';

const tabs = [
  { id: 'listings', label: 'Listings' },
  { id: 'promotions', label: 'Promotions' },
  { id: 'payments', label: 'Payment history' },
];

function SellerPremiumPage() {
  const { navigate } = useApp();
  const [properties, setProperties] = useState([]);
  const [transactions, setTransactions] = useState([]);
  const [activeTab, setActiveTab] = useState('listings');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const propertyId = new URLSearchParams(window.location.search).get('propertyId');

  const load = useCallback(() => Promise.all([
    api('/properties/mine/'),
    api('/transactions/'),
  ]).then(([listings, sales]) => {
    setProperties(listings);
    setTransactions(sales);
    setError('');
  }).catch((requestError) => setError(requestError.message)).finally(() => setLoading(false)), []);

  useEffect(() => { load(); }, [load]);

  const pendingProperty = properties.find((item) => String(item.id) === String(propertyId));
  const approvedProperties = properties.filter((property) => property.status === 'approved');
  const saleHistory = transactions.filter((item) => item.commission_id && item.commission_amount !== null);

  const listingColumns = [
    { label: 'Property', render: (property) => <><strong>{property.title}</strong><br /><span className="muted">{property.property_code} · {property.city}</span></> },
    { label: 'Listed price', render: (property) => `₹${Number(property.price || 0).toLocaleString('en-IN')}` },
    { label: 'Status', render: (property) => <span className={`status-pill status-${property.status}`}>{property.status}</span> },
  ];
  const promotionColumns = [
    { label: 'Property', render: (property) => <><strong>{property.title}</strong><br /><span className="muted">{property.property_code} · {property.city}</span></> },
    { label: 'Promotion status', render: (property) => property.is_featured ? `Featured${property.featured_until ? ` until ${new Date(property.featured_until).toLocaleDateString()}` : ''}` : 'Not featured' },
  ];
  const paymentColumns = [
    { label: 'Property / buyer', render: (item) => <><strong>{item.booking?.property?.title || 'Property sale'}</strong><br /><span className="muted">Buyer: {item.booking?.buyer?.username || '—'}</span></> },
    { label: 'Sale date', render: (item) => item.completed_at ? new Date(item.completed_at).toLocaleString() : 'Sale recorded' },
    { label: 'Buyer total', render: (item) => `₹${Number(item.agreed_amount || 0).toLocaleString('en-IN')}` },
    { label: 'Commission', render: (item) => `${item.commission_rate}% · ₹${Number(item.commission_amount || 0).toLocaleString('en-IN')}` },
    { label: 'Seller net', render: (item) => `₹${Number(item.seller_net_amount || 0).toLocaleString('en-IN')}` },
    { label: 'Payout status', render: (item) => <span className={`status-pill status-${item.seller_payout_status || 'due'}`}>{item.seller_payout_status || 'due'}</span> },
    { label: 'Paid date', render: (item) => item.seller_paid_at ? new Date(item.seller_paid_at).toLocaleString() : '—' },
  ];

  return (
    <section className="premium-page">
      <button className="back-link" type="button" onClick={() => navigate('/dashboard')}>← Back to seller dashboard</button>
      <header className="premium-hero">
        <p className="eyebrow">SELLER PAYMENTS</p>
        <h1>Promote your listings.</h1>
        <p className="muted">There is no monthly seller subscription. Haven records its percentage commission when a sale is confirmed.</p>
        {pendingProperty && <div className="premium-upload-note"><strong>Property submitted:</strong> {pendingProperty.title} · {pendingProperty.status}. Track its review status below.</div>}
      </header>

      {error && <div className="alert error" role="alert">{error}<button className="text-button" type="button" onClick={load}>Retry</button></div>}
      {loading ? <p className="notice">Loading your listings and sale settlements...</p> : <>
        <div className="premium-tabs" role="tablist" aria-label="Seller payments and promotions">
          {tabs.map((tab) => <button key={tab.id} id={`premium-tab-${tab.id}`} className={`premium-tab ${activeTab === tab.id ? 'active' : ''}`} type="button" role="tab" aria-selected={activeTab === tab.id} aria-controls={`premium-panel-${tab.id}`} onClick={() => setActiveTab(tab.id)}>{tab.label}</button>)}
        </div>

        {activeTab === 'listings' && <section className="premium-section" id="premium-panel-listings" role="tabpanel" aria-labelledby="premium-tab-listings">
          <div className="premium-section-heading"><div><p className="eyebrow">LISTINGS</p><h2>Your property submissions</h2></div><span className="muted">Track listing status and listed prices.</span></div>
          <PaginatedDataTable rows={properties} columns={listingColumns} emptyMessage="Upload a property to see its listing status here." />
        </section>}

        {activeTab === 'promotions' && <section className="premium-section" id="premium-panel-promotions" role="tabpanel" aria-labelledby="premium-tab-promotions">
          <div className="premium-section-heading"><div><p className="eyebrow">FEATURED PROMOTIONS</p><h2>Promotion status</h2></div><span className="muted">Only approved properties can be featured.</span></div>
          <PaginatedDataTable rows={approvedProperties} columns={promotionColumns} emptyMessage="Featured promotions will be available after a property is approved." />
        </section>}

        {activeTab === 'payments' && <section className="premium-section" id="premium-panel-payments" role="tabpanel" aria-labelledby="premium-tab-payments">
          <div className="premium-section-heading"><div><p className="eyebrow">SALE SETTLEMENT</p><h2>Commission & payout history</h2></div><span className="muted">Commission is recorded after a sale is confirmed.</span></div>
          <PaginatedDataTable rows={saleHistory} columns={paymentColumns} emptyMessage="Commission and seller payout details will appear after a sale is recorded." />
        </section>}
      </>}
    </section>
  );
}

export default SellerPremiumPage;
