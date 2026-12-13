import { useEffect, useState } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';
import PropertyCard from '../components/PropertyCard';

const initialFilters = {
  propertyType: '',
  listingStatus: '',
  minPrice: '',
  maxPrice: '',
  bedrooms: '',
  minArea: '',
  maxArea: '',
  sortBy: 'newest',
};

function getAreaInSquareFeet(property) {
  const area = Number(property.area);
  if (!Number.isFinite(area) || area < 0) return null;

  const unit = String(property.area_unit || '').toLowerCase().replace(/[^a-z0-9]/g, '');
  const squareFeetFactors = {
    sqft: 1,
    sft: 1,
    squarefoot: 1,
    squarefeet: 1,
    ft2: 1,
    sqm: 10.7639104167,
    squaremeter: 10.7639104167,
    squaremeters: 10.7639104167,
    m2: 10.7639104167,
    acre: 43560,
    acres: 43560,
  };
  const factor = squareFeetFactors[unit];
  return factor ? area * factor : null;
}

function MarketplacePage({ user }) {
  const { navigate } = useApp();
  const [properties, setProperties] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [notice, setNotice] = useState('');
  const [filters, setFilters] = useState(initialFilters);

  const loadProperties = () => api('/properties/')
    .then(setProperties)
    .catch((requestError) => setError(requestError.message))
    .finally(() => setLoading(false));

  useEffect(() => {
    loadProperties();
    const refreshVisibleListings = () => {
      if (document.visibilityState === 'visible') loadProperties();
    };
    window.addEventListener('focus', refreshVisibleListings);
    document.addEventListener('visibilitychange', refreshVisibleListings);
    return () => {
      window.removeEventListener('focus', refreshVisibleListings);
      document.removeEventListener('visibilitychange', refreshVisibleListings);
    };
  }, []);

  const addFavorite = async (property) => {
    if (!user || user.role !== 'buyer') {
      navigate(user ? '/dashboard' : '/login');
      return;
    }
    try {
      await api('/favorites/', { method: 'POST', body: { property_id: property.id } });
      setNotice(`${property.title} added to your cart.`);
    } catch (requestError) {
      setNotice(requestError.message);
    }
  };

  const requestProperty = async (property) => {
    if (!user || user.role !== 'buyer') {
      navigate(user ? '/dashboard' : '/login');
      return;
    }
    try {
      await api('/bookings/', {
        method: 'POST',
        body: { property_id: Number(property.id), message: '' },
      });
      navigate('/bookings');
    } catch (requestError) {
      setNotice(requestError.message);
    }
  };

  const searchTerm = query.trim().toLowerCase();
  const filtered = properties.filter((property) => {
    const searchMatches = !searchTerm || (
      `${property.property_code} ${property.title} ${property.address} ${property.city} ${property.property_type}`
        .toLowerCase()
        .includes(searchTerm)
    );
    const propertyTypeMatches = !filters.propertyType || property.property_type === filters.propertyType;
    const statusMatches = !filters.listingStatus || property.status === filters.listingStatus;
    const price = Number(property.buyer_total_price ?? property.price);
    const priceMatches = (
      (filters.minPrice === '' || (Number.isFinite(price) && price >= Number(filters.minPrice)))
      && (filters.maxPrice === '' || (Number.isFinite(price) && price <= Number(filters.maxPrice)))
    );
    const bedrooms = Number(property.bedrooms);
    const bedroomMatches = !filters.bedrooms || (
      filters.bedrooms === '4+' ? bedrooms >= 4 : bedrooms === Number(filters.bedrooms)
    );
    const areaInSqFt = getAreaInSquareFeet(property);
    const hasAreaFilter = filters.minArea !== '' || filters.maxArea !== '';
    const areaMatches = !hasAreaFilter || (
      areaInSqFt !== null
      && (filters.minArea === '' || areaInSqFt >= Number(filters.minArea))
      && (filters.maxArea === '' || areaInSqFt <= Number(filters.maxArea))
    );

    return searchMatches && propertyTypeMatches && statusMatches && priceMatches && bedroomMatches && areaMatches;
  });

  const visibleProperties = [...filtered].sort((first, second) => {
    if (filters.sortBy === 'price-low') return Number(first.buyer_total_price ?? first.price) - Number(second.buyer_total_price ?? second.price);
    if (filters.sortBy === 'price-high') return Number(second.buyer_total_price ?? second.price) - Number(first.buyer_total_price ?? first.price);
    if (filters.sortBy === 'area-large') {
      return (getAreaInSquareFeet(second) || 0) - (getAreaInSquareFeet(first) || 0);
    }
    return new Date(second.created_at || 0) - new Date(first.created_at || 0);
  });
  const activeFilterCount = Object.entries(filters).filter(([key, value]) => (
    key === 'sortBy' ? value !== 'newest' : Boolean(value)
  )).length + (searchTerm ? 1 : 0);
  const clearFilters = () => {
    setQuery('');
    setFilters(initialFilters);
  };
  const updateFilter = (key) => (event) => {
    setFilters((current) => ({ ...current, [key]: event.target.value }));
  };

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
          <span className="muted" aria-live="polite">
            {filtered.length} of {properties.length} propert{properties.length === 1 ? 'y' : 'ies'}
          </span>
        </div>
        {notice && <div className="alert success">{notice}<button className="text-button" type="button" onClick={() => setNotice('')}>Dismiss</button></div>}
        {error && <div className="alert error">{error}<button className="text-button" type="button" onClick={() => { setError(''); setLoading(true); loadProperties(); }}>Try again</button></div>}
        <section className="marketplace-filters" aria-label="Property filters">
          <div className="marketplace-filter-heading">
            <div>
              <p className="eyebrow">REFINE YOUR SEARCH</p>
              <h3>Find the right property</h3>
            </div>
            <button type="button" className="filter-reset" onClick={clearFilters} disabled={!activeFilterCount}>
              Clear filters{activeFilterCount > 0 ? ` (${activeFilterCount})` : ''}
            </button>
          </div>
          <div className="marketplace-filter-grid">
            <label className="marketplace-filter-field">
              <span>Property type</span>
              <select aria-label="Filter by property type" value={filters.propertyType} onChange={updateFilter('propertyType')}>
                <option value="">All property types</option>
                <option value="land">Land</option>
                <option value="building">Building</option>
                <option value="apartment">Apartment</option>
                <option value="commercial">Commercial</option>
              </select>
            </label>
            <label className="marketplace-filter-field">
              <span>Listing status</span>
              <select aria-label="Filter by listing status" value={filters.listingStatus} onChange={updateFilter('listingStatus')}>
                <option value="">Available &amp; sold</option>
                <option value="approved">Available</option>
                <option value="sold">Sold</option>
              </select>
            </label>
            <label className="marketplace-filter-field">
              <span>Minimum budget</span>
              <div className="filter-number-wrap">
                <span aria-hidden="true">$</span>
                <input aria-label="Minimum budget" type="number" min="0" step="1000" placeholder="No minimum" value={filters.minPrice} onChange={updateFilter('minPrice')} />
              </div>
            </label>
            <label className="marketplace-filter-field">
              <span>Maximum budget</span>
              <div className="filter-number-wrap">
                <span aria-hidden="true">$</span>
                <input aria-label="Maximum budget" type="number" min="0" step="1000" placeholder="No maximum" value={filters.maxPrice} onChange={updateFilter('maxPrice')} />
              </div>
            </label>
            <label className="marketplace-filter-field">
              <span>Bedrooms</span>
              <select aria-label="Filter by bedrooms" value={filters.bedrooms} onChange={updateFilter('bedrooms')}>
                <option value="">Any bedroom count</option>
                <option value="1">1 bedroom</option>
                <option value="2">2 bedrooms</option>
                <option value="3">3 bedrooms</option>
                <option value="4+">4+ bedrooms</option>
              </select>
            </label>
            <label className="marketplace-filter-field">
              <span>Minimum area (sq ft)</span>
              <input aria-label="Minimum area in square feet" type="number" min="0" step="100" placeholder="Any size" value={filters.minArea} onChange={updateFilter('minArea')} />
            </label>
            <label className="marketplace-filter-field">
              <span>Maximum area (sq ft)</span>
              <input aria-label="Maximum area in square feet" type="number" min="0" step="100" placeholder="Any size" value={filters.maxArea} onChange={updateFilter('maxArea')} />
            </label>
            <label className="marketplace-filter-field">
              <span>Sort by</span>
              <select aria-label="Sort properties" value={filters.sortBy} onChange={updateFilter('sortBy')}>
                <option value="newest">Newest first</option>
                <option value="price-low">Price: low to high</option>
                <option value="price-high">Price: high to low</option>
                <option value="area-large">Largest area</option>
              </select>
            </label>
          </div>
          <p className="marketplace-filter-summary" aria-live="polite">
            Showing {visibleProperties.length} {visibleProperties.length === 1 ? 'match' : 'matches'}
            {activeFilterCount ? ` · ${activeFilterCount} active ${activeFilterCount === 1 ? 'filter' : 'filters'}` : ''}
          </p>
        </section>
        {loading ? <p className="notice">Loading properties...</p> : visibleProperties.length ? (
          <div className="listing-grid">
            {visibleProperties.map((property) => <PropertyCard key={property.id} property={property} onFavorite={user?.role !== 'seller' && user?.role !== 'admin' ? addFavorite : null} onRequest={user?.role !== 'seller' && user?.role !== 'admin' ? requestProperty : null} />)}
          </div>
        ) : <div className="empty-state"><span className="empty-icon">⌕</span><h3>No properties match these filters</h3><p>Adjust your search or clear the filters to see all available listings.</p><button className="outline-button" type="button" onClick={clearFilters}>Clear all filters</button></div>}
      </section>
    </>
  );
}

export default MarketplacePage;
