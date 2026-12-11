import { useEffect, useState } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';
import PropertyCard from '../components/PropertyCard';

function MarketplacePage({ user }) {
  const { navigate } = useApp();
  const [properties, setProperties] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [notice, setNotice] = useState('');

  const loadProperties = () => api('/properties/')
    .then(setProperties)
    .catch((requestError) => setError(requestError.message))
    .finally(() => setLoading(false));

  useEffect(() => { loadProperties(); }, []);

  const addFavorite = async (property) => {
    if (!user || user.role !== 'buyer') {
      navigate(user ? '/dashboard' : '/login');
      return;
    }
    try {
      await api('/favorites/', { method: 'POST', body: { property_id: property.id } });
      setNotice(`${property.title} added to your watchlist.`);
    } catch (requestError) {
      setNotice(requestError.message);
    }
  };

  const filtered = properties.filter((property) => (
    `${property.title} ${property.city} ${property.property_type}`.toLowerCase().includes(query.toLowerCase())
  ));

  return (
    <>
      <section className="hero">
        <div className="hero-copy">
          <p className="eyebrow">A PLACE TO BEGIN</p>
          <h1>Find a property<br />that feels like <em>yours.</em></h1>
          <p className="hero-description">Explore thoughtful listings, reviewed by our team and shared by local property owners.</p>
          <label className="search-box">
            <span aria-hidden="true">⌕</span>
            <input aria-label="Search by property or city" placeholder="Search by city, home, or land" value={query} onChange={(event) => setQuery(event.target.value)} />
            <button type="button" onClick={() => document.querySelector('.listing-grid')?.scrollIntoView({ behavior: 'smooth' })}>Explore</button>
          </label>
        </div>
        <div className="hero-art" aria-hidden="true">
          <div className="sun-disc" />
          <div className="hero-house"><div /><span /></div>
          <div className="hero-ground" />
        </div>
        <div className="hero-caption"><span>01</span> CURATED HOMES · LOCAL OWNERS</div>
      </section>
      <section className="listing-section">
        <div className="section-heading listing-heading">
          <div><p className="eyebrow">THE COLLECTION</p><h2>Explore properties</h2></div>
          <span className="muted">{properties.length} reviewed listing{properties.length === 1 ? '' : 's'}</span>
        </div>
        {notice && <div className="alert success">{notice}<button className="text-button" type="button" onClick={() => setNotice('')}>Dismiss</button></div>}
        {error && <div className="alert error">{error}<button className="text-button" type="button" onClick={() => { setError(''); setLoading(true); loadProperties(); }}>Try again</button></div>}
        {loading ? <p className="notice">Loading properties...</p> : filtered.length ? (
          <div className="listing-grid">
            {filtered.map((property) => <PropertyCard key={property.id} property={property} onFavorite={user?.role !== 'seller' && user?.role !== 'admin' ? addFavorite : null} />)}
          </div>
        ) : <div className="empty-state"><span className="empty-icon">⌂</span><h3>No matching properties yet</h3><p>Try a different city or check back as new homes are reviewed.</p></div>}
      </section>
    </>
  );
}

export default MarketplacePage;
