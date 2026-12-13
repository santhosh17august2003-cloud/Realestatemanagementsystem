import { useApp } from '../AppContext';
import PropertyPhoto from './PropertyPhoto';

function PropertyCard({ property, onFavorite, onRequest }) {
  const { navigate } = useApp();
  const image = property.media?.find((item) => item.media_type === 'image');
  return (
    <article className="property-card">
      <button
        className="property-image"
        onClick={() => navigate(`/property/${property.id}`)}
        type="button"
        aria-label={`View ${property.title}`}
      >
        {image && <PropertyPhoto photo={image} alt="" aria-hidden="true" />}
        {!image && <span>{property.property_type}</span>}
        <span className="type-pill">{property.property_type}</span>
        {property.status === 'sold' && <span className="sold-pill">SOLD</span>}
      </button>
      <div className="property-card-body">
        <p className="property-code">{property.property_code}</p>
        <div className="property-price">₹{Number(property.buyer_total_price ?? property.price).toLocaleString('en-IN', { minimumFractionDigits: 0, maximumFractionDigits: 2 })}</div>
        <p className="muted">Includes {Number(property.commission_rate_percent || 1)}% commission</p>
        <button className="property-title" onClick={() => navigate(`/property/${property.id}`)} type="button">
          {property.title}
        </button>
        <p className="muted">{property.city} · {property.area} {property.area_unit}</p>
        <div className="property-card-bottom">
          <span>{property.bedrooms ? `${property.bedrooms} beds · ` : ''}{property.bathrooms ? `${property.bathrooms} baths` : property.property_type}</span>
          {onFavorite && property.status !== 'sold' && <div className="property-card-actions">
            <button className="cart-add-button" onClick={() => onFavorite(property)} type="button">Add to cart</button>
            {onRequest && <button className="cart-request-button" onClick={() => onRequest(property)} type="button">Request</button>}
          </div>}
        </div>
      </div>
    </article>
  );
}

export default PropertyCard;
