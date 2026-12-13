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
  expect(await screen.findByText(/no properties match these filters/i)).toBeInTheDocument();

  fireEvent.click(screen.getByRole('button', { name: 'Admin' }));
  expect(screen.getByRole('heading', { name: /administrator sign in/i })).toBeInTheDocument();
});

test('Explore filters by property type, budget, bedroom count, and converted area', async () => {
  sessionStorage.clear();
  window.history.replaceState({}, '', '/');
  window.scrollTo = jest.fn();
  global.fetch = jest.fn(() => Promise.resolve({
    ok: true,
    status: 200,
    json: () => Promise.resolve([
      {
        id: 1,
        property_code: 'HAVEN001',
        title: 'Meadow land',
        property_type: 'land',
        city: 'Springfield',
        price: '90000.00',
        area: '5000.00',
        area_unit: 'sq ft',
        status: 'approved',
      },
      {
        id: 2,
        property_code: 'HAVEN002',
        title: 'Central apartment',
        property_type: 'apartment',
        city: 'Springfield',
        price: '240000.00',
        area: '800.00',
        area_unit: 'sq m',
        bedrooms: 2,
        status: 'approved',
      },
      {
        id: 3,
        property_code: 'HAVEN003',
        title: 'Garden apartment',
        property_type: 'apartment',
        city: 'Springfield',
        price: '350000.00',
        area: '1100.00',
        area_unit: 'sq ft',
        bedrooms: 3,
        status: 'sold',
      },
    ]),
  }));
  render(<App />);

  expect(await screen.findByRole('button', { name: 'View Central apartment' })).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('Filter by property type'), { target: { value: 'apartment' } });
  fireEvent.change(screen.getByLabelText('Minimum budget'), { target: { value: '200000' } });
  fireEvent.change(screen.getByLabelText('Maximum area in square feet'), { target: { value: '9000' } });
  fireEvent.change(screen.getByLabelText('Filter by bedrooms'), { target: { value: '2' } });

  expect(screen.getByRole('button', { name: 'View Central apartment' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'View Meadow land' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'View Garden apartment' })).not.toBeInTheDocument();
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

test('property detail opens all listing images in a navigable lightbox', async () => {
  sessionStorage.clear();
  window.history.replaceState({}, '', '/property/8');
  window.scrollTo = jest.fn();
  const property = {
    id: 8,
    title: 'Garden home',
    property_type: 'building',
    address: '1 Garden Road',
    city: 'Springfield',
    price: '275000.00',
    area: '1400.00',
    area_unit: 'sq ft',
    description: 'A bright garden home.',
    status: 'approved',
    media: Array.from({ length: 5 }, (_, index) => ({ id: index + 1, media_type: 'image', url: `/images/garden-${index + 1}.jpg` })),
  };
  global.fetch = jest.fn(() => Promise.resolve({
    ok: true,
    status: 200,
    json: () => Promise.resolve(property),
  }));
  render(<App />);

  fireEvent.click(await screen.findByRole('button', { name: 'View Garden home image 1 of 5' }));
  expect(screen.getByRole('dialog', { name: 'Garden home image gallery' })).toBeInTheDocument();
  expect(screen.getByText(/Image 1 of 5/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Next image' }));
  expect(screen.getByText(/Image 2 of 5/)).toBeInTheDocument();
});

test('new property form requires five images before submit', async () => {
  Object.defineProperty(URL, 'createObjectURL', { configurable: true, writable: true, value: jest.fn(() => 'blob:test-image') });
  Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, writable: true, value: jest.fn() });
  sessionStorage.clear();
  sessionStorage.setItem('haven_access', 'seller-access');
  window.history.replaceState({}, '', '/seller/new');
  window.scrollTo = jest.fn();
  global.fetch = jest.fn((url) => Promise.resolve({
    ok: true,
    status: 200,
    json: () => Promise.resolve(url.endsWith('/auth/me/')
      ? { id: 2, username: 'seller-one', role: 'seller' }
      : {}),
  }));
  const { container } = render(<App />);

  fireEvent.change(await screen.findByLabelText('Listing title'), { target: { value: 'New listing' } });
  fireEvent.change(screen.getByLabelText('Description'), { target: { value: 'A test property.' } });
  fireEvent.change(screen.getByLabelText('Price (INR)'), { target: { value: '1000000' } });
  fireEvent.change(screen.getByLabelText('Street address'), { target: { value: '1 Garden Road' } });
  fireEvent.change(screen.getByLabelText('City'), { target: { value: 'Springfield' } });
  fireEvent.change(screen.getByLabelText('Area'), { target: { value: '1000' } });
  const image = new File(['photo'], 'front.jpg', { type: 'image/jpeg' });
  fireEvent.change(container.querySelector('input[type="file"]'), { target: { files: [image] } });
  expect(await screen.findByText('1 / 5 minimum')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Submit listing for review' }));

  expect(await screen.findByText(/upload at least 5 property images/i)).toBeInTheDocument();
  expect(global.fetch).toHaveBeenCalledTimes(1);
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
  let listingStatus = 'approved';
  global.fetch = jest.fn((url) => Promise.resolve({
    ok: true,
    status: 200,
    json: () => {
      if (url.endsWith('/auth/me/')) return Promise.resolve({ id: 2, username: 'seller-one', role: 'seller' });
      if (url.endsWith('/properties/mine/')) return Promise.resolve([{ ...listing, status: listingStatus }]);
      if (url.endsWith('/mark-sold/')) {
        listingStatus = 'sold';
        return Promise.resolve({ ...listing, status: listingStatus });
      }
      return Promise.resolve([]);
    },
  }));
  window.prompt = jest.fn(() => '275000');
  render(<App />);

  fireEvent.click(await screen.findByRole('button', { name: 'Mark as sold' }));
  expect(await screen.findByText('sold')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Marked as sold' })).toBeDisabled();
  expect(screen.queryByRole('button', { name: 'Edit' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Remove' })).not.toBeInTheDocument();
});

test('seller must read and accept commission bond terms before signature upload appears', async () => {
  sessionStorage.clear();
  sessionStorage.setItem('haven_access', 'seller-access');
  window.history.replaceState({}, '', '/dashboard');
  window.scrollTo = jest.fn();
  const requiredBond = { status: 'required', commission_rate_percent: '10.00', review_note: '' };
  let bondState = requiredBond;
  global.fetch = jest.fn((url, options = {}) => Promise.resolve({
    ok: true,
    status: 200,
    json: () => Promise.resolve(
      url.endsWith('/auth/me/')
        ? { id: 2, username: 'seller-one', role: 'seller' }
        : url.endsWith('/seller/bond/reminders/due/')
          ? { sent: 0 }
          : url.endsWith('/seller/bond/') && options.method === 'POST'
            ? (bondState = { ...requiredBond, id: 4, status: 'pending', terms_accepted_at: new Date().toISOString() })
            : url.endsWith('/seller/bond/')
              ? bondState
              : url.endsWith('/seller/profile/')
                ? { verification_status: 'verified', seller_type: 'individual', documents: [] }
                : [],
    ),
  }));
  render(<App />);

  expect(await screen.findByRole('heading', { name: 'Commission bond' })).toBeInTheDocument();
  expect(screen.getByText(/No commission payment is due before a Haven-facilitated sale is completed/i)).toBeInTheDocument();
  expect(screen.queryByLabelText(/Signature image/)).not.toBeInTheDocument();
  fireEvent.click(screen.getByLabelText(/I have read and agree to the commission and payment terms/i));
  const signatureInput = screen.getByLabelText(/Signature image/);
  expect(signatureInput).toBeInTheDocument();
  fireEvent.change(signatureInput, { target: { files: [new File(['signature'], 'signature.png', { type: 'image/png' })] } });
  fireEvent.click(screen.getByRole('button', { name: 'Sign and submit commission bond' }));

  expect(await screen.findByText(/sent to the admin for review/i)).toBeInTheDocument();
  const submission = global.fetch.mock.calls.find(([url, options]) => url.endsWith('/seller/bond/') && options.method === 'POST');
  expect(submission[1].body.get('has_read_agreed')).toBe('true');
  expect(submission[1].body.get('signature_image').name).toBe('signature.png');
});

test('seller listing table paginates and keeps page controls in sync', async () => {
  sessionStorage.clear();
  sessionStorage.setItem('haven_access', 'seller-access');
  window.history.replaceState({}, '', '/dashboard');
  window.scrollTo = jest.fn();
  const listings = Array.from({ length: 6 }, (_, index) => ({
    id: index + 1,
    property_code: `HAVEN${String(index + 1).padStart(3, '0')}`,
    title: `Test listing ${index + 1}`,
    city: 'Coimbatore',
    price: '1000000.00',
    status: 'pending',
    listing_fee_paid: true,
    media: Array.from({ length: 5 }, (_, imageIndex) => ({ id: `${index + 1}-${imageIndex + 1}`, media_type: 'image', url: `/images/listing-${index + 1}-${imageIndex + 1}.jpg` })),
  }));
  global.fetch = jest.fn((url) => Promise.resolve({
    ok: true,
    status: 200,
    json: () => Promise.resolve(
      url.endsWith('/auth/me/')
        ? { id: 2, username: 'seller-one', role: 'seller' }
        : url.endsWith('/properties/mine/')
          ? listings
          : url.endsWith('/seller/profile/')
            ? { verification_status: 'verified', seller_type: 'individual', documents: [] }
            : [],
    ),
  }));

  render(<App />);

  expect(await screen.findByText('Page 1 of 2')).toBeInTheDocument();
  expect(screen.getByText('Test listing 1')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'View Test listing 1 image 5' })).toBeInTheDocument();
  expect(screen.queryByText('Test listing 6')).not.toBeInTheDocument();
  fireEvent.click(screen.getAllByRole('button', { name: 'Next' })[0]);
  expect(await screen.findByText('Test listing 6')).toBeInTheDocument();
  expect(screen.queryByText('Test listing 1')).not.toBeInTheDocument();
  fireEvent.click(screen.getAllByRole('button', { name: 'Previous' })[0]);
  expect(await screen.findByText('Test listing 1')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('tab', { name: /Enquiries/ }));
  expect(await screen.findByText('No enquiries yet.')).toBeInTheDocument();
  expect(screen.queryByText('Test listing 1')).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('tab', { name: /Listings/ }));
  expect(await screen.findByText('Test listing 1')).toBeInTheDocument();
});

test('buyer can switch to seller and start a verified listing workflow', async () => {
  sessionStorage.clear();
  sessionStorage.setItem('haven_access', 'buyer-access');
  window.history.replaceState({}, '', '/dashboard');
  window.scrollTo = jest.fn();
  global.fetch = jest.fn((url) => Promise.resolve({
    ok: true,
    status: 200,
    json: () => Promise.resolve(url.endsWith('/auth/me/')
      ? { id: 3, username: 'buyer-one', role: 'buyer' }
      : url.endsWith('/seller/activate/')
        ? { id: 3, username: 'buyer-one', role: 'seller' }
        : []),
  }));
  render(<App />);

  fireEvent.click(await screen.findByRole('button', { name: 'Become a seller' }));
  expect(await screen.findByRole('heading', { name: /your property listings/i })).toBeInTheDocument();
  expect(global.fetch).toHaveBeenCalledWith(
    expect.stringContaining('/seller/activate/'),
    expect.objectContaining({ method: 'POST' }),
  );
});

test('seller payments page hides monthly plans and reports gateway configuration errors', async () => {
  sessionStorage.clear();
  sessionStorage.setItem('haven_access', 'seller-access');
  window.history.replaceState({}, '', '/seller/premium');
  window.scrollTo = jest.fn();
  global.fetch = jest.fn((url, options = {}) => {
    if (url.endsWith('/auth/me/')) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ id: 2, username: 'seller-one', role: 'seller' }) });
    }
    if (url.endsWith('/plans/')) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve([
        { id: 2, name: 'Seller Monthly', plan_type: 'subscription', amount: '1999.00', currency: 'INR', duration_days: 30, property_limit: 10 },
        { id: 3, name: 'Optional listing fee', plan_type: 'listing', amount: '199.00', currency: 'INR' },
      ]) });
    }
    if (url.endsWith('/properties/mine/')) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve([{
        id: 3, title: 'Pending home', property_code: 'HAVEN003', city: 'Springfield',
        listing_fee_paid: false, status: 'pending',
      }]) });
    }
    if (url.endsWith('/payments/')) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve([]) });
    }
    if (url.endsWith('/payments/orders/') && options.method === 'POST') {
      return Promise.resolve({ ok: false, status: 503, json: () => Promise.resolve({ detail: 'Razorpay test credentials are not configured.' }) });
    }
    throw new Error(`Unexpected API request: ${url}`);
  });

  render(<App />);

  expect(await screen.findByRole('heading', { name: /promote your listings/i })).toBeInTheDocument();
  expect(screen.getByText(/no monthly seller subscription/i)).toBeInTheDocument();
  expect(await screen.findByText('Pending home')).toBeInTheDocument();
  expect(screen.queryByText('Seller Monthly')).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: /pay listing fee/i }));
  expect(await screen.findByRole('alert')).toHaveTextContent(/razorpay test credentials are not configured/i);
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
  fireEvent.click(screen.getByRole('button', { name: /payments/i }));
  expect(await screen.findByText('No payment records yet.')).toBeInTheDocument();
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

test('admin can view sold properties and the approved list explains when it is empty', async () => {
  sessionStorage.clear();
  sessionStorage.setItem('haven_access', 'admin-access');
  window.history.replaceState({}, '', '/admin/sold-properties');
  window.scrollTo = jest.fn();
  const soldProperty = {
    id: 3,
    property_code: 'HAVEN003',
    title: 'Garden apartment',
    address: '3 Garden Road',
    city: 'Springfield',
    property_type: 'apartment',
    price: '350000.00',
    area: '1100.00',
    area_unit: 'sq ft',
    status: 'sold',
    updated_at: '2026-12-11T08:00:00Z',
    seller: { username: 'seller-three', email: 'seller3@example.com' },
  };
  global.fetch = jest.fn((url) => Promise.resolve({
    ok: true,
    status: 200,
    json: () => Promise.resolve(url.endsWith('/auth/me/')
      ? { id: 2, username: 'admin-one', role: 'admin' }
      : [soldProperty]),
  }));
  const view = render(<App />);

  expect(await screen.findByRole('heading', { name: /sold properties/i })).toBeInTheDocument();
  expect(await screen.findByText('HAVEN003')).toBeInTheDocument();
  expect(screen.getByText('seller3@example.com')).toBeInTheDocument();
  view.unmount();

  window.history.replaceState({}, '', '/admin/approved-properties');
  render(<App />);
  expect(await screen.findByRole('heading', { name: /approved properties/i })).toBeInTheDocument();
  expect(await screen.findByText(/no currently approved properties/i)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: /view sold properties/i })).toBeInTheDocument();
});
