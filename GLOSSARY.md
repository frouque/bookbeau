# BookBeau

BookBeau is a booking service shared by many beauty salons. These are the words we use for the people, bookings and payments it handles.

## People and programs

**Client**:
The person who books an appointment. A client has no account and is known only by a name and a phone number.
_Avoid_: Customer, user

**Salon website**:
A program that calls BookBeau on behalf of one **Salon**.
_Avoid_: Client, API client

**Salon**:
A business registered with BookBeau. All of its data is separate from that of other salons.
_Avoid_: Tenant, shop

**Owner**:
The one account that manages everything in a **Salon**.
_Avoid_: Admin

**Stylist**:
An account that takes appointments and manages only its own data.
_Avoid_: Employee

**Staff**:
The **Owner** and the **Stylists** of a **Salon**.

## Booking

**Service**:
A treatment in a **Salon**'s catalog, with a duration and a price.

**Reservation**:
A **Client**'s appointment with a **Stylist** for a **Service**.
_Avoid_: Booking (as a noun in the contract), order

**Slot**:
The time range a **Reservation** takes in a **Stylist**'s schedule.

**Hold**:
The limited time during which an unconfirmed **Reservation** keeps its **Slot**.

**Confirmation**:
The step that turns a held **Reservation** into a definite one, by entering the code sent to the **Client** or by **Staff** on the client's behalf.
_Avoid_: Verification

## Payment

**Deposit**:
The share of the price a **Client** pays in advance, once the **Reservation** is confirmed.
_Avoid_: Fee, payment (when the deposit is meant)

**Waive**:
A decision by **Staff** not to collect a **Deposit**.

**Needs attention**:
Said of a **Reservation** whose message, **Deposit** or refund failed, so that **Staff** must step in.
