import { useCallback, useEffect, useState } from "react";

// A small sample shop. The shopper picks products from the Admin catalogue; the cart value is
// added up by the backend from those prices. Nobody types a value or a number of minutes:
// leave the cart alone and the backend notices it has gone idle (see abandonment.py).

type Customer = { id: string; first_name: string; last_name: string; email: string };
type Product = { id: string; name: string; category: string; price: number };
type CartItem = { product_id: string; name: string; price: number; qty: number };
type Cart = {
  cart_id: number;
  items: CartItem[];
  cart_value: number;
  status: "open" | "abandoned" | "purchased";
  last_activity_at: string;
  decision_id: string | null;
};

async function call<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json() as Promise<T>;
}

const post = <T,>(url: string, body?: unknown) =>
  call<T>(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });

const STATUS_TEXT: Record<Cart["status"], string> = {
  open: "Open. If you leave it idle, the system will treat it as abandoned.",
  abandoned: "Abandoned. The system has already decided how to follow up.",
  purchased: "Purchased. No more reminders will be sent for this cart.",
};

export default function StorefrontPage() {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [customerId, setCustomerId] = useState("");
  const [cart, setCart] = useState<Cart | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadCart = useCallback(async (id: string) => {
    if (!id) return setCart(null);
    try {
      setCart(await call<Cart>(`/api/carts/${id}`));
    } catch {
      setCart(null); // 404 = this customer has no cart yet
    }
  }, []);

  useEffect(() => {
    Promise.all([call<Customer[]>("/api/v1/customers/"), call<Product[]>("/api/v1/products/")])
      .then(([c, p]) => {
        setCustomers(c);
        setProducts(p);
      })
      .catch((e: Error) => setError(`Could not load the shop: ${e.message}`));
  }, []);

  // Refresh every few seconds so the status flips from open to abandoned on screen.
  useEffect(() => {
    loadCart(customerId);
    if (!customerId) return;
    const timer = setInterval(() => loadCart(customerId), 10000);
    return () => clearInterval(timer);
  }, [customerId, loadCart]);

  async function add(productId: string) {
    setError(null);
    try {
      setCart(await post<Cart>("/api/carts/items", { customer_id: customerId, product_id: productId, qty: 1 }));
    } catch (e) {
      setError(`Could not add to cart: ${(e as Error).message}`);
    }
  }

  async function buy() {
    setError(null);
    try {
      await post(`/api/carts/${customerId}/purchase`);
      await loadCart(customerId);
    } catch (e) {
      setError(`Could not complete the purchase: ${(e as Error).message}`);
    }
  }

  const canShop = customerId !== "";
  const canBuy = cart !== null && cart.status !== "purchased" && cart.items.length > 0;

  return (
    <div>
      <h2 className="step-title">Sample storefront</h2>
      <p className="muted">
        Pick a customer, add products, then leave without buying. The cart value comes from the product prices and
        the idle time is measured by the system.
      </p>
      {error && <p style={{ color: "var(--red)" }}>{error}</p>}

      <label className="field">
        Shopping as
        <select value={customerId} onChange={(e) => setCustomerId(e.target.value)}>
          <option value="">Select customer</option>
          {customers.map((c) => (
            <option key={c.id} value={c.id}>
              {c.first_name} {c.last_name} ({c.email})
            </option>
          ))}
        </select>
      </label>

      <div className="grid cols-2">
        <div className="card">
          <h3 className="eyebrow">Products</h3>
          {products.length === 0 && <p className="muted">No products yet. Add some on the Admin tab.</p>}
          {products.map((p) => (
            <div key={p.id} className="row" style={{ alignItems: "center", justifyContent: "space-between" }}>
              <span>
                {p.name} <span className="muted">({p.category})</span>
              </span>
              <span>
                ${p.price.toFixed(2)}{" "}
                <button className="btn primary" disabled={!canShop} onClick={() => add(p.id)}>
                  Add
                </button>
              </span>
            </div>
          ))}
        </div>

        <div className="card">
          <h3 className="eyebrow">Cart</h3>
          {!cart && <p className="muted">{canShop ? "The cart is empty." : "Select a customer first."}</p>}
          {cart &&
            cart.items.map((i) => (
              <div key={i.product_id} className="row" style={{ justifyContent: "space-between" }}>
                <span>
                  {i.qty} × {i.name}
                </span>
                <span>${(i.price * i.qty).toFixed(2)}</span>
              </div>
            ))}
          {cart && (
            <>
              <p>
                <strong>Total ${cart.cart_value.toFixed(2)}</strong>
              </p>
              <p className="muted">{STATUS_TEXT[cart.status]}</p>
            </>
          )}
          <button className="btn primary" disabled={!canBuy} onClick={buy}>
            Buy now
          </button>
        </div>
      </div>
    </div>
  );
}