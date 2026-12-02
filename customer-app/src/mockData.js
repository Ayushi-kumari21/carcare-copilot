// Fake data used until the FastAPI backend is ready.
// Shapes here should match what the backend will return, so swapping is easy.

export const DEMO_VIN = '1HGCV1F34LA012345'
export const DEMO_OTP = '1234'

// ---------- PUBLIC layer (visible before OTP) ----------
// In the real app this comes from the NHTSA vPIC + Recalls APIs.
export const publicCars = {
  [DEMO_VIN]: {
    vin: DEMO_VIN,
    year: 2020,
    make: 'Honda',
    model: 'Accord',
    trim: 'EX',
    engine: '1.5L Turbo I4',
    bodyClass: 'Sedan',
    plant: 'Marysville, Ohio',
    recalls: [
      {
        campaign: 'DEMO-20V-001',
        component: 'Fuel system',
        summary: 'Low-pressure fuel pump may fail, which can cause the engine to stall.',
        remedy: 'Dealer will replace the fuel pump free of charge.',
      },
    ],
    // Known owner on file -> OTP flow. Unknown VINs -> signup flow.
    hasOwner: true,
    maskedEmail: 's***@gmail.com',
  },
}

// ---------- PRIVATE layer (only after OTP) ----------
export const privateCars = {
  [DEMO_VIN]: {
    owner: { name: 'Sarah Miller', email: 's***@gmail.com', phone: '+1 ***-***-4821' },
    odometer: 48230,
    lastService: '2026-03-14',
    items: [
      {
        id: 'brakes',
        name: 'Front brake pads',
        icon: '🛑',
        urgency: 'critical',
        safety: true,
        finding: 'Pads at 3 mm (replace at 3 mm, new pads are 10 mm).',
        why: 'Worn pads increase stopping distance and can damage the rotors.',
        costNow: 289,
        skipCost: {
          1: { min: 289, max: 350, risk: 'Squealing; stopping distance increases.' },
          3: { min: 520, max: 680, risk: 'Metal-on-metal: rotors likely need replacing.' },
          6: { min: 750, max: 1100, risk: 'Rotors + calipers; real risk of brake failure.' },
        },
        options: [
          { id: 'oem', label: 'OEM Honda pads', price: 289, warranty: '12 mo / 12k mi', note: 'Factory fit and feel.' },
          { id: 'after', label: 'Premium aftermarket', price: 219, warranty: '24 mo / 24k mi', note: 'Ceramic, low dust.' },
          { id: 'value', label: 'Value pads', price: 169, warranty: '6 mo / 6k mi', note: 'Cheapest safe option.' },
        ],
      },
      {
        id: 'oil',
        name: 'Engine oil & filter',
        icon: '🛢️',
        urgency: 'high',
        safety: false,
        finding: 'Overdue by 1,200 miles. Oil life at 5%.',
        why: 'Turbo engines are hard on oil. Old oil wears the turbo and timing chain.',
        costNow: 89,
        skipCost: {
          1: { min: 89, max: 89, risk: 'Small extra engine wear.' },
          3: { min: 89, max: 400, risk: 'Sludge build-up; possible turbo wear.' },
          6: { min: 400, max: 3200, risk: 'Turbo or engine damage possible.' },
        },
        options: [
          { id: 'oem', label: 'Honda Genuine 0W-20', price: 89, warranty: 'Dealer record', note: 'Keeps warranty history clean.' },
          { id: 'after', label: 'Full synthetic (Mobil 1)', price: 74, warranty: 'Dealer record', note: 'Same spec, lower price.' },
        ],
      },
      {
        id: 'tires',
        name: 'Tire rotation',
        icon: '🛞',
        urgency: 'medium',
        safety: false,
        finding: 'Front tires 5/32", rear 7/32". Uneven wear.',
        why: 'Rotating evens out wear so all four tires last longer.',
        costNow: 39,
        skipCost: {
          1: { min: 39, max: 39, risk: 'No real change.' },
          3: { min: 39, max: 220, risk: 'Front tires wear faster; may need 2 new tires sooner.' },
          6: { min: 380, max: 520, risk: 'Front pair likely needs replacing.' },
        },
        options: [
          { id: 'oem', label: 'Rotation + balance', price: 59, warranty: '—', note: 'Smoother ride.' },
          { id: 'value', label: 'Rotation only', price: 39, warranty: '—', note: 'Quick, 20 minutes.' },
        ],
      },
      {
        id: 'cabin',
        name: 'Cabin air filter',
        icon: '🌬️',
        urgency: 'low',
        safety: false,
        finding: 'Last replaced 22,000 miles ago.',
        why: 'A dirty filter means weaker A/C and more dust and pollen inside.',
        costNow: 45,
        skipCost: {
          1: { min: 45, max: 45, risk: 'No change.' },
          3: { min: 45, max: 45, risk: 'Slightly weaker airflow.' },
          6: { min: 45, max: 60, risk: 'Musty smell, weaker A/C.' },
        },
        options: [
          { id: 'oem', label: 'Honda filter', price: 45, warranty: '—', note: 'Installed by dealer.' },
          { id: 'value', label: 'Aftermarket filter', price: 29, warranty: '—', note: 'Same fit.' },
        ],
      },
    ],
  },
}

export const serviceCenters = [
  { id: 'apex', name: 'Apex Honda', address: '1200 Main St', distance: '2.1 mi' },
  { id: 'prime', name: 'Prime Honda', address: '88 Oak Ave', distance: '4.6 mi' },
]

export const slots = [
  'Thu, Dec 3 · 9:00 AM',
  'Thu, Dec 3 · 2:30 PM',
  'Fri, Dec 4 · 8:00 AM',
  'Fri, Dec 4 · 11:30 AM',
  'Sat, Dec 5 · 10:00 AM',
]

export const declineReasons = [
  { id: 'cost', label: '💸 Too expensive' },
  { id: 'time', label: '⏰ No time right now' },
  { id: 'trust', label: '🤔 Not sure I need it' },
]

export const warningLightSamples = [
  {
    id: 'check-engine',
    name: 'Check engine',
    img: '/samples/check-engine.svg',
    meaning: 'The engine computer found a problem. Often minor (loose gas cap), sometimes serious.',
    action: 'If steady: book a check this week. If flashing: stop driving and call us.',
    severity: 'high',
  },
  {
    id: 'oil',
    name: 'Oil pressure',
    img: '/samples/oil.svg',
    meaning: 'Oil pressure is too low. The engine can be damaged within minutes.',
    action: 'Pull over safely and turn the engine off. Do not keep driving.',
    severity: 'critical',
  },
  {
    id: 'tpms',
    name: 'Tire pressure',
    img: '/samples/tpms.svg',
    meaning: 'One or more tires are under-inflated.',
    action: 'Check tire pressures at the next gas station (33 psi for your car).',
    severity: 'medium',
  },
]
