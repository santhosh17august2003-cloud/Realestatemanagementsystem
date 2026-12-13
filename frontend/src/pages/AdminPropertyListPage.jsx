import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import { useApp } from '../AppContext';
import './AdminPropertyListPage.css';

const pageDetails = {
  approved: {
    title: 'Approved properties',
    eyebrow: 'AVAILABLE LISTINGS',
    description: 'Listings approved for buyers to explore.',
    emptyTitle: 'No currently approved properties',
    emptyDescription: 'This list excludes sold listings. Check the sold register to see completed sales.',
    searchPlaceholder: 'Search approved listings',
    dateHeading: 'Updated',
  },
  sold: {
    title: 'Sold properties',
    eyebrow: 'COMPLETED SALES',
    description: 'Properties confirmed sold by the seller or an administrator. They stay visible with a SOLD label for seven days, then leave customer pages.',
    emptyTitle: 'No properties marked as sold',
    emptyDescription: 'When a seller or administrator confirms an approved listing as sold, it will appear here.',
    searchPlaceholder: 'Search sold listings',
    dateHeading: 'Marked sold',
  },
};

function AdminPropertyListPage({ status }) {
  const { navigate } = useApp();
  const details = pageDetails[status];
  const [properties, setProperties] = useState([]);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [markingSoldId, setMarkingSoldId] = useState(null);

  const load = useCallback(() => {
    setLoading(true);
    setError('');
    api(`/properties/?status=${encodeURIComponent(status)}`)
      .then((response) => {
        // Accept both ordinary DRF lists and paginated responses. Asking the
        // API for the selected status also keeps the approved register in sync
        // with the admin review decision.
        const items = Array.isArray(response) ? response : response?.results;
        if (!Array.isArray(items)) {
          throw new Error('The properties response was not a list.');
        }
        setProperties(items.filter((property) => property.status === status));
      })
      .catch((requestError) => setError(requestError.message))
      .finally(() => setLoading(false));
  }, [status]);

  useEffect(() => {
    load();
  }, [load]);

  const markSold = async (property) => {
    const saleAmount = window.prompt(
      `Enter the seller's agreed amount before the ${property.commission_rate_percent || 1}% commission for ${property.title} (INR):`,
      String(property.price || ''),
    );
    if (saleAmount === null) return;
    setMarkingSoldId(property.id);
    setError('');
    try {
      await api(`/properties/${property.id}/mark-sold/`, {
        method: 'POST',
        body: { sale_amount: saleAmount },
      });
      load();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setMarkingSoldId(null);
    }
  };

  const cancelSale = async (property) => {
    const reason = window.prompt(
      `Cancel the Haven sale and commission record for ${property.title}? The listing will be hidden from customers.`,
      'Seller completed the sale through another website',
    );
    if (reason === null || !reason.trim()) return;
    setMarkingSoldId(property.id);
    setError('');
    try {
      await api(`/properties/${property.id}/cancel-sale/`, {
        method: 'POST',
        body: { reason: reason.trim() },
      });
      load();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setMarkingSoldId(null);
    }
  };

  const searchTerm = search.trim().toLowerCase();
  const visibleProperties = properties.filter((property) => (
    `${property.property_code} ${property.title} ${property.address} ${property.city} ${property.seller?.username} ${property.seller?.email}`
      .toLowerCase()
      .includes(searchTerm)
  ));

  return (
    <section className="admin-property-page">
      <button className="admin-property-back" type="button" onClick={() => navigate('/dashboard')}>
        ← Back to review workspace
      </button>
      <header className="admin-property-header">
        <div>
          <p className="admin-property-eyebrow">HAVEN · ADMINISTRATION · {details.eyebrow}</p>
          <h1>{details.title}</h1>
          <p>{details.description}</p>
        </div>
        <nav className="admin-property-switcher" aria-label="Property status lists">
          <button
            className={status === 'approved' ? 'is-active' : ''}
            type="button"
            aria-current={status === 'approved' ? 'page' : undefined}
            onClick={() => navigate('/admin/approved-properties')}
          >
            Approved
          </button>
          <button
            className={status === 'sold' ? 'is-active' : ''}
            type="button"
            aria-current={status === 'sold' ? 'page' : undefined}
            onClick={() => navigate('/admin/sold-properties')}
          >
            Sold
          </button>
        </nav>
      </header>

      {error && (
        <div className="admin-property-error" role="alert">
          <span>{error}</span>
          <button type="button" onClick={load}>Retry</button>
        </div>
      )}

      <div className="admin-property-toolbar">
        <label>
          <span className="admin-property-search-icon" aria-hidden="true">⌕</span>
          <span className="visually-hidden">Search {status} properties</span>
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder={details.searchPlaceholder}
          />
        </label>
        <span className="admin-property-count" role="status">
          {loading ? 'Loading listings…' : `${visibleProperties.length} ${visibleProperties.length === 1 ? 'listing' : 'listings'}`}
        </span>
        <button type="button" onClick={load} disabled={loading}>
          {loading ? 'Refreshing…' : 'Refresh listings'}
        </button>
      </div>

      {loading ? (
        <p className="admin-property-state" role="status">Loading {status} properties…</p>
      ) : visibleProperties.length ? (
        <div className="admin-property-table-wrap">
          <table className="admin-property-table">
            <thead>
              <tr>
                <th scope="col">Property code</th>
                <th scope="col">Property</th>
                <th scope="col">Seller</th>
                <th scope="col">Location</th>
                <th scope="col">Type</th>
                <th scope="col">Area</th>
                <th scope="col">Price</th>
                <th scope="col">{details.dateHeading}</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {visibleProperties.map((property) => (
                <tr key={property.id}>
                  <td><span className="admin-property-code">{property.property_code}</span></td>
                  <td>
                    <strong>{property.title}</strong>
                    <span className="admin-property-secondary">{property.address}</span>
                  </td>
                  <td>
                    {property.seller?.first_name || property.seller?.username || '—'}
                    <span className="admin-property-secondary">{property.seller?.email}</span>
                  </td>
                  <td>{property.city || '—'}</td>
                  <td className="admin-property-type">{property.property_type || '—'}</td>
                  <td>{property.area ? `${Number(property.area).toLocaleString()} ${property.area_unit || ''}` : '—'}</td>
                  <td className="admin-property-price">
                    {Number.isFinite(Number(property.price))
                      ? new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(Number(property.price))
                      : '—'}
                  </td>
                  <td>{property.updated_at ? new Date(property.updated_at).toLocaleDateString() : '—'}</td>
                  <td>{status === 'approved' ? (
                    <button type="button" disabled={markingSoldId === property.id} onClick={() => markSold(property)}>{markingSoldId === property.id ? 'Updating…' : 'Mark sold'}</button>
                  ) : (
                    <button type="button" disabled={markingSoldId === property.id} onClick={() => cancelSale(property)}>{markingSoldId === property.id ? 'Updating…' : 'Cancel sale'}</button>
                  )}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="admin-property-empty">
          <span aria-hidden="true">{properties.length ? '⌕' : status === 'approved' ? '✓' : '⌂'}</span>
          <h2>{properties.length ? 'No matching properties' : details.emptyTitle}</h2>
          <p>{properties.length ? 'Try another code, title, seller, or location.' : details.emptyDescription}</p>
          {!properties.length && status === 'approved' && (
            <button type="button" onClick={() => navigate('/admin/sold-properties')}>
              View sold properties
            </button>
          )}
          {properties.length > 0 && (
            <button type="button" onClick={() => setSearch('')}>Clear search</button>
          )}
        </div>
      )}
    </section>
  );
}

export default AdminPropertyListPage;
