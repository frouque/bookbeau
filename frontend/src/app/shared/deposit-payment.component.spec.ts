import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { ApiService } from '../core/api/api.service';
import { PaymentRead } from '../core/api/models';
import { DepositPaymentComponent } from './deposit-payment.component';

const checkoutUrl = 'https://checkout.stripe.test/1';

async function render(responses: Partial<PaymentRead>[], justPaid = false) {
  let calls = 0;
  const getPayment = () => {
    const response = responses[Math.min(calls++, responses.length - 1)];
    return of({ amountCents: 1300, currency: 'cad', checkoutUrl: null, ...response } as PaymentRead);
  };
  TestBed.configureTestingModule({ providers: [{ provide: ApiService, useValue: { getPayment } }] });
  const fixture = TestBed.createComponent(DepositPaymentComponent);
  fixture.componentRef.setInput('reservationId', 7);
  fixture.componentRef.setInput('justPaid', justPaid);
  fixture.detectChanges();
  await vi.advanceTimersByTimeAsync(10_000);
  fixture.detectChanges();
  return { element: fixture.nativeElement as HTMLElement, calls: () => calls };
}

describe('DepositPaymentComponent', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('waits for the checkout, then links to it', async () => {
    const { element, calls } = await render([
      { status: 'pending' },
      { status: 'awaiting_payment', checkoutUrl },
    ]);
    const link = element.querySelector<HTMLAnchorElement>('a.deposit-button');
    expect(link?.href).toBe(checkoutUrl);
    expect(link?.textContent).toContain('13.00');
    expect(calls()).toBe(2);
  });

  it('does not ask again after paying, and shows the deposit as paid', async () => {
    const waiting = await render([{ status: 'awaiting_payment', checkoutUrl }], true);
    expect(waiting.element.querySelector('a')).toBeNull();
    TestBed.resetTestingModule();

    const { element, calls } = await render(
      [{ status: 'awaiting_payment', checkoutUrl }, { status: 'paid', checkoutUrl }],
      true,
    );
    expect(element.textContent).toContain('Deposit paid');
    expect(calls()).toBe(2);
  });
});
