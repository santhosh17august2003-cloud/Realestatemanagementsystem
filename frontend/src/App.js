import { useEffect, useState } from 'react';
import './App.css';
import { AppContext } from './AppContext';
import { api, clearSession, getAccessToken, setSession } from './api';
import AdminDashboard from './pages/AdminDashboard';
import AdminLoginPage from './pages/AdminLoginPage';
import AdminRegisterPage from './pages/AdminRegisterPage';
import AdminApprovedPropertiesPage from './pages/AdminApprovedPropertiesPage';
import AdminSoldPropertiesPage from './pages/AdminSoldPropertiesPage';
import BuyerDashboard from './pages/BuyerDashboard';
import LoginPage from './pages/LoginPage';
import MarketplacePage from './pages/MarketplacePage';
import PasswordResetConfirmPage from './pages/PasswordResetConfirmPage';
import PasswordResetRequestPage from './pages/PasswordResetRequestPage';
import PropertyDetailPage from './pages/PropertyDetailPage';
import RegisterPage from './pages/RegisterPage';
import SellerDashboard from './pages/SellerDashboard';
import SellerPremiumPage from './pages/SellerPremiumPage';
import PropertyForm from './components/PropertyForm';
import VoicePhraseSettings from './pages/VoicePhraseSettings';

function App() {
  const [path, setPath] = useState(window.location.pathname);
  const [user, setUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(Boolean(getAccessToken()));

  useEffect(() => {
    const handlePopState = () => setPath(window.location.pathname);
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  useEffect(() => {
    if (!getAccessToken()) return;
    api('/auth/me/')
      .then(setUser)
      .catch(() => {
        clearSession();
        setUser(null);
      })
      .finally(() => setAuthLoading(false));
  }, []);

  const navigate = (nextPath) => {
    const nextUrl = new URL(nextPath, window.location.origin);
    window.history.pushState({}, '', nextUrl);
    setPath(nextUrl.pathname);
    window.scrollTo(0, 0);
  };

  const logout = () => {
    clearSession();
    setUser(null);
    navigate('/');
  };

  const authenticate = async (credentials) => {
    const tokens = await api('/auth/token/', {
      method: 'POST',
      body: credentials,
      authenticated: false,
    });
    setSession(tokens);
    try {
      return await api('/auth/me/');
    } catch (error) {
      clearSession();
      throw error;
    }
  };

  const signIn = async (credentials) => {
    const currentUser = await authenticate(credentials);
    setUser(currentUser);
    navigate('/');
  };

  const signInAsAdmin = async (credentials) => {
    const currentUser = await authenticate(credentials);
    if (currentUser.role !== 'admin') {
      clearSession();
      setUser(null);
      throw new Error('This account does not have administrator access.');
    }
    setUser(currentUser);
    navigate('/dashboard');
  };

  let page;
  if (path === '/register') {
    page = <RegisterPage />;
  } else if (path === '/login') {
    page = <LoginPage onLogin={signIn} />;
  } else if (path === '/password-reset') {
    page = <PasswordResetRequestPage />;
  } else if (path === '/password-reset/confirm') {
    page = <PasswordResetConfirmPage />;
  } else if (authLoading) {
    page = <p className="notice">Checking your session...</p>;
  } else if (path === '/account/voice') {
    page = user?.role === 'admin'
      ? <VoicePhraseSettings />
      : user
        ? <p className="notice">Voice phrase setup is available to administrators only.</p>
        : <AdminLoginPage onAdminLogin={signInAsAdmin} />;
  } else if (path === '/admin-login') {
    page = user?.role === 'admin'
      ? <AdminDashboard />
      : <AdminLoginPage onAdminLogin={signInAsAdmin} />;
  } else if (path === '/admin/register' || path === '/admin/users/new') {
    page = user?.role === 'admin'
      ? <AdminRegisterPage />
      : user
        ? <p className="notice">Only administrators can register another admin account.</p>
        : <AdminLoginPage
          registrationFlow
          onAdminLogin={signInAsAdmin}
        />;
  } else if (path === '/admin/approved-properties') {
    page = user?.role === 'admin'
      ? <AdminApprovedPropertiesPage />
      : user
        ? <p className="notice">Only administrators can view approved properties.</p>
        : <AdminLoginPage onAdminLogin={signInAsAdmin} />;
  } else if (path === '/admin/sold-properties') {
    page = user?.role === 'admin'
      ? <AdminSoldPropertiesPage />
      : user
        ? <p className="notice">Only administrators can view sold properties.</p>
        : <AdminLoginPage onAdminLogin={signInAsAdmin} />;
  } else if (path === '/dashboard' || path === '/watchlist' || path === '/bookings') {
    if (!user) {
      page = <LoginPage onLogin={signIn} />;
    } else if (user.role === 'seller') {
      page = <SellerDashboard />;
    } else if (user.role === 'admin') {
      page = <AdminDashboard />;
    } else {
      page = <BuyerDashboard />;
    }
  } else if (path === '/seller/premium' || path === '/seller/payments') {
    page = !user ? <LoginPage onLogin={signIn} /> : user.role === 'seller'
      ? <SellerPremiumPage />
      : <p className="notice">Seller plans and payments are available to seller accounts.</p>;
  } else if (path === '/seller/new' || path.startsWith('/seller/edit/')) {
    page = !user ? <LoginPage onLogin={signIn} /> : user.role === 'seller'
      ? <PropertyForm propertyId={path.startsWith('/seller/edit/') ? path.split('/').pop() : null} />
      : <p className="notice">This workspace is available to seller accounts.</p>;
  } else if (path.startsWith('/property/')) {
    page = <PropertyDetailPage propertyId={path.split('/').pop()} user={user} />;
  } else {
    page = <MarketplacePage user={user} />;
  }

  return (
    <AppContext.Provider value={{ user, setUser, navigate, logout, signIn, setSession }}>
      <div className="app-shell">
        <header className="topbar">
          <button className="brand" onClick={() => navigate('/')} type="button">
            <span className="brand-mark">H</span>
            <span>Haven<span className="brand-light">Properties</span></span>
          </button>
          <nav className="top-nav" aria-label="Main navigation">
            <button type="button" onClick={() => navigate('/')}>Explore</button>
            <button className="nav-admin" type="button" onClick={() => navigate('/admin-login')}>Admin</button>
            {user && <button type="button" onClick={() => navigate('/dashboard')}>{user.role === 'buyer' ? 'Bookings' : user.role === 'seller' ? 'Seller workspace' : 'Dashboard'}</button>}
            {user?.role === 'admin' && <button type="button" onClick={() => navigate('/account/voice')}>Voice phrase</button>}
            {!user ? (
              <>
                <button type="button" onClick={() => navigate('/login')}>Log in</button>
                <button className="nav-cta" type="button" onClick={() => navigate('/register')}>Create account</button>
              </>
            ) : (
              <button type="button" onClick={logout}>Sign out</button>
            )}
          </nav>
        </header>
        <main className="page-container">{page}</main>
        <footer className="footer">A clearer way to find your next place.</footer>
      </div>
    </AppContext.Provider>
  );
}

export default App;
