import { useState } from 'react';
import { api } from '../api';

const SCRIPT_ID = 'razorpay-checkout-script';

function loadRazorpay() {
  if (window.Razorpay) return Promise.resolve();
  const existing = document.getElementById(SCRIPT_ID);
  if (existing) {
    return new Promise((resolve, reject) => {
      existing.addEventListener('load', resolve, { once: true });
      existing.addEventListener('error', reject, { once: true });
    });
  }
  return new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.id = SCRIPT_ID;
    script.src = 'https://checkout.razorpay.com/v1/checkout.js';
    script.onload = resolve;
    script.onerror = () => reject(new Error('Unable to load the secure payment checkout.'));
    document.body.appendChild(script);
  });
}

function RazorpayCheckoutButton({ plan, propertyId, onSuccess, label }) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const checkout = async () => {
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const order = await api('/payments/orders/', {
        method: 'POST',
        body: {
          plan_id: plan.id,
          ...(propertyId ? { property_id: propertyId } : {}),
        },
      });
      await loadRazorpay();
      const modal = new window.Razorpay({
        key: order.key_id,
        amount: order.amount,
        currency: order.currency,
        name: order.name,
        description: order.description,
        order_id: order.order_id,
        prefill: order.prefill,
        handler: async (paymentResponse) => {
          try {
            await api('/payments/verify/', {
              method: 'POST',
              body: paymentResponse,
            });
            setSuccess('Payment verified. Your account has been updated.');
            if (onSuccess) await onSuccess();
          } catch (requestError) {
            setError(requestError.message);
          }
        },
      });
      modal.on('payment.failed', (event) => {
        setError(event.error?.description || 'Payment was not completed.');
      });
      modal.open();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="checkout-action">
      <button className="outline-button" type="button" disabled={saving} onClick={checkout}>
        {saving ? 'Preparing checkout…' : label || `Pay ₹${Number(plan.amount).toLocaleString('en-IN')}`}
      </button>
      {error && <span className="checkout-error" role="alert">{error}</span>}
      {success && <span className="checkout-success" role="status">{success}</span>}
    </div>
  );
}

export default RazorpayCheckoutButton;
