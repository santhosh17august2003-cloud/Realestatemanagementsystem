import { fireEvent, render, screen } from '@testing-library/react';
import App from './App';

test('renders the property marketplace', async () => {
  sessionStorage.clear();
  window.history.replaceState({}, '', '/');
  window.scrollTo = jest.fn();
  global.fetch = jest.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: () => Promise.resolve([]),
  });
  render(<App />);

  expect(screen.getByRole('heading', { name: /find a property/i })).toBeInTheDocument();
  expect(await screen.findByText(/no matching properties yet/i)).toBeInTheDocument();

  fireEvent.click(screen.getByRole('button', { name: 'Admin' }));
  expect(screen.getByRole('heading', { name: /administrator sign in/i })).toBeInTheDocument();
});

test('sold properties remain visible in Explore but cannot be watched or requested', async () => {
  sessionStorage.clear();
  sessionStorage.setItem('haven_access', 'buyer-access');
  window.history.replaceState({}, '', '/');
  window.scrollTo = jest.fn();
  const soldProperty = {
    id: 8,
    property_code: 'HAVEN008',
    title: 'Garden home',
    property_type: 'building',
    address: '12 Garden Road',
    city: 'Springfield',
    price: '275000.00',
    area: '1400.00',
    area_unit: 'sq ft',
    description: 'A home with a garden.',
    status: 'sold',
    seller: { username: 'seller-one' },
    media: [],
  };
  global.fetch = jest.fn((url) => Promise.resolve({
    ok: true,
    status: 200,
    json: () => Promise.resolve(
      url.endsWith('/auth/me/')
        ? { id: 1, username: 'buyer-one', role: 'buyer' }
        : url.endsWith('/properties/')
          ? [soldProperty]
          : soldProperty,
    ),
  }));
  render(<App />);

  expect(await screen.findByText('SOLD')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Add to watchlist' })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'View Garden home' }));
  expect(await screen.findByRole('status')).toHaveTextContent(/no longer available for requests/i);
  expect(screen.queryByRole('button', { name: 'Request a viewing' })).not.toBeInTheDocument();
});

test('seller can mark an approved listing sold from the dashboard', async () => {
  sessionStorage.clear();
  sessionStorage.setItem('haven_access', 'seller-access');
  window.history.replaceState({}, '', '/dashboard');
  window.scrollTo = jest.fn();
  const listing = {
    id: 8,
    property_code: 'HAVEN008',
    title: 'Garden home',
    city: 'Springfield',
    price: '275000.00',
    status: 'approved',
    media: [],
  };
  global.fetch = jest.fn((url) => Promise.resolve({
    ok: true,
    status: 200,
    json: () => Promise.resolve(
      url.endsWith('/auth/me/')
        ? { id: 2, username: 'seller-one', role: 'seller' }
        : url.endsWith('/properties/mine/')
          ? [listing]
          : url.endsWith('/mark-sold/')
            ? { ...listing, status: 'sold' }
            : [],
    ),
  }));
  render(<App />);

  fireEvent.click(await screen.findByRole('button', { name: 'Mark as sold' }));
  expect(await screen.findByText('sold')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Mark as sold' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Edit' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Remove' })).not.toBeInTheDocument();
});

test('does not allow a buyer account through the admin login page', async () => {
  sessionStorage.clear();
  window.history.replaceState({}, '', '/admin-login');
  window.scrollTo = jest.fn();
  global.fetch = jest.fn((url) => Promise.resolve({
    ok: true,
    status: 200,
    json: () => Promise.resolve(
      url.endsWith('/auth/token/')
        ? { access: 'buyer-access', refresh: 'buyer-refresh' }
        : { id: 1, username: 'buyer-one', role: 'buyer' },
    ),
  }));
  render(<App />);

  fireEvent.change(screen.getByLabelText('Username'), { target: { value: 'buyer-one' } });
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'password' } });
  fireEvent.click(screen.getByRole('button', { name: 'Sign in to admin' }));

  expect(await screen.findByRole('alert')).toHaveTextContent(/does not have administrator access/i);
  expect(sessionStorage.getItem('haven_access')).toBeNull();
});

test('admin login opens the dashboard and registration stays a separate protected action', async () => {
  sessionStorage.clear();
  window.history.replaceState({}, '', '/admin-login');
  window.scrollTo = jest.fn();
  const originalCreateObjectURL = URL.createObjectURL;
  const originalRevokeObjectURL = URL.revokeObjectURL;
  URL.createObjectURL = jest.fn(() => 'blob:admin-property-image');
  URL.revokeObjectURL = jest.fn();
  global.fetch = jest.fn((url) => Promise.resolve({
    ok: true,
    status: 200,
    json: () => Promise.resolve(
      url.endsWith('/auth/token/')
        ? { access: 'admin-access', refresh: 'admin-refresh' }
        : url.endsWith('/auth/me/')
          ? { id: 2, username: 'admin-one', role: 'admin' }
          : url.endsWith('/properties/')
            ? [{
              id: 12,
              title: 'Garden home',
              property_type: 'building',
              address: '12 Garden Road',
              city: 'Springfield',
              price: '275000.00',
              area: '1400.00',
              area_unit: 'sq ft',
              description: 'A home with a garden.',
              status: 'pending',
              seller: { username: 'seller-one', email: 'seller@example.com' },
              media: [{
                id: 34,
                file_name: 'front.jpg',
                media_type: 'image',
                url: 'http://localhost:8000/api/property-media/34/content/',
              }],
            }]
            : [],
    ),
    blob: () => Promise.resolve(new Blob(['image bytes'], { type: 'image/jpeg' })),
  }));
  const view = render(<App />);

  fireEvent.click(screen.getByRole('button', { name: /register admin account/i }));
  expect(window.location.pathname).toBe('/admin/register');
  expect(screen.getByRole('heading', { name: /administrator sign in/i })).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('Username'), { target: { value: 'admin-one' } });
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'admin-password' } });
  fireEvent.click(screen.getByRole('button', { name: 'Sign in to admin' }));

  expect(await screen.findByRole('heading', { name: /review workspace/i })).toBeInTheDocument();
  expect(sessionStorage.getItem('haven_access')).toBe('admin-access');
  const image = await screen.findByRole('img', { name: 'Garden home evidence' });
  expect(image).toHaveAttribute('src', 'blob:admin-property-image');
  const mediaRequest = global.fetch.mock.calls.find(([url]) => url.includes('/property-media/'));
  expect(mediaRequest[1].headers.Authorization).toBe('Bearer admin-access');
  fireEvent.click(screen.getByRole('button', { name: /register admin/i }));
  expect(await screen.findByRole('heading', { name: /register an administrator/i })).toBeInTheDocument();
  view.unmount();
  if (originalCreateObjectURL) URL.createObjectURL = originalCreateObjectURL;
  else delete URL.createObjectURL;
  if (originalRevokeObjectURL) URL.revokeObjectURL = originalRevokeObjectURL;
  else delete URL.revokeObjectURL;
});

test('admin approved-properties page lists only approved properties with Haven codes', async () => {
  sessionStorage.clear();
  sessionStorage.setItem('haven_access', 'admin-access');
  window.history.replaceState({}, '', '/admin/approved-properties');
  window.scrollTo = jest.fn();
  global.fetch = jest.fn((url) => Promise.resolve({
    ok: true,
    status: 200,
    json: () => Promise.resolve(url.endsWith('/auth/me/')
      ? { id: 2, username: 'admin-one', role: 'admin' }
      : [
        {
          id: 1,
          property_code: 'HAVEN001',
          title: 'Approved home',
          address: '1 Garden Road',
          city: 'Springfield',
          property_type: 'building',
          price: '275000.00',
          status: 'approved',
          seller: { username: 'seller-one', email: 'seller@example.com' },
        },
        {
          id: 2,
          property_code: 'HAVEN002',
          title: 'Pending land',
          address: '2 Meadow Lane',
          city: 'Springfield',
          property_type: 'land',
          price: '90000.00',
          status: 'pending',
          seller: { username: 'seller-two', email: 'seller2@example.com' },
        },
      ]),
  }));
  render(<App />);

  expect(await screen.findByRole('heading', { name: /approved properties/i })).toBeInTheDocument();
  expect(await screen.findByText('HAVEN001')).toBeInTheDocument();
  expect(screen.getByRole('table')).toBeInTheDocument();
  expect(screen.queryByText('HAVEN002')).not.toBeInTheDocument();
});
