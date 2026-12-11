import { useEffect, useState } from 'react';
import { api } from '../api';
import { useApp } from '../AppContext';
import './AdminApprovedPropertiesPage.css';

function AdminApprovedPropertiesPage() {
  const { navigate } = useApp();
  const [properties, setProperties] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = () => {
    setLoading(true);
    setError('');
    api('/properties/')
      .then((items) => setProperties(items.filter((property) => property.status === 'approved')))
      .catch((requestError) => setError(requestError.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <section className="admin-approved-page">
      <button className="approved-back-button" type="button" onClick={() => navigate('/dashboard')}>
        ← Back to admin dashboard
      </button>
      <header className="approved-header">
        <p>HAVEN · ADMINISTRATION</p>
        <h1>Approved properties</h1>
        <span>Approved listings with their Haven property codes.</span>
      </header>

      {error && (
        <div className="approved-error" role="alert">
          <span>{error}</span>
          <button type="button" onClick={load}>Retry</button>
        </div>
      )}

      {loading ? (
        <p className="approved-state" role="status">Loading approved properties...</p>
      ) : properties.length ? (
        <div className="approved-table-wrap">
          <table className="approved-table">
            <thead>
              <tr>
                <th scope="col">Property code</th>
                <th scope="col">Property</th>
                <th scope="col">Seller</th>
                <th scope="col">City</th>
                <th scope="col">Type</th>
                <th scope="col">Price</th>
              </tr>
            </thead>
            <tbody>
              {properties.map((property) => (
                <tr key={property.id}>
                  <td><span className="approved-code">{property.property_code}</span></td>
                  <td>
                    <strong>{property.title}</strong>
                    <span className="approved-address">{property.address}</span>
                  </td>
                  <td>
                    {property.seller?.first_name || property.seller?.username}
                    <span className="approved-address">{property.seller?.email}</span>
                  </td>
                  <td>{property.city}</td>
                  <td className="approved-type">{property.property_type}</td>
                  <td>${Number(property.price).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : !error ? (
        <p className="approved-state">No approved properties yet.</p>
      ) : null}
    </section>
  );
}

export default AdminApprovedPropertiesPage;
