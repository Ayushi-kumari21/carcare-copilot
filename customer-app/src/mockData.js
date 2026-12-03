// Fake data used until the FastAPI backend is ready.
// Shapes here should match what the backend will return, so swapping is easy.

export const DEMO_VIN = '1HGCV1F37LA012345'
export const DEMO_OTP = '1234'

// ---------- PUBLIC layer (visible before OTP) ----------
// In the real app this comes from the NHTSA vPIC + Recalls APIs.
export const publicCars = {
  [DEMO_VIN]: {
    vin: DEMO_VIN,
    year: 2020,
    make: 'Honda',
    model: 'Accord',
    trim: 'Sport',
    engine: '1.5L Turbo I4',
    bodyClass: 'Sedan/Saloon',
    plant: 'Marysville, Ohio',
    recalls: [
      {
        campaign: 'DEMO-20V-001',
        component: 'Fuel system',
        // headline = one short sentence for the list; summary = full NHTSA text for "Details".
        headline: 'Fuel pump may fail and cause the engine to stall.',
        summary: 'Placeholder text. The real NHTSA summary comes from the backend and is usually several sentences long, naming every affected model and explaining the risk in detail.',
        remedy: 'Dealer will replace the fuel pump free of charge.',
      },
    ],
    // Known owner on file -> OTP flow. Unknown VINs -> signup flow.
    hasOwner: true,
    maskedEmail: 's***@gmail.com',
    source: 'cached', // 'live' when fetched from NHTSA just now
    fetchedAt: '2026-12-03T04:00:00Z',
  },
}

// ---------- PRIVATE layer (only after OTP) ----------
export const privateCars = {
  [DEMO_VIN]: {
    owner: { name: 'Sarah Miller', email: 's***@gmail.com', phone: '+1 ***-***-4821' },
    serviceCenter: { id: 'apex', name: 'Apex Honda' },
    odometer: 48230,
    odometerEstimated: false,
    lastService: '2026-03-14',
    today: '2026-12-08',
    summary: { critical: 1, high: 1, medium: 1, low: 2, text: '1 critical · 1 high · 1 medium · 2 can wait' },
    openRecalls: { count: 1, text: '1 free recall repair available', headlines: ['Fuel pump may fail and cause the engine to stall.'] },
    costNote: 'Sample prices for the demo. Your dealer confirms the final price.',
    items: [
      {
        id: 'brakes',
        name: 'Front brake pads',
        icon: '🛑',
        urgency: 'critical',
        safety: true,
        finding: 'Pads at 3 mm (replace at 3 mm, new pads are 10 mm).',
        why: 'Worn pads increase stopping distance and can damage the rotors.',
        dueText: 'Replace now.',
        advice: "Don't wait: this affects how fast you can stop.",
        milesLeft: 0,
        daysLeft: 0,
        locked: true,
        lockReason: 'Safety item: brakes can’t be deferred.',
        canDefer: false,
        // Where this finding comes from: measured, service record, or estimate.
        source: { type: 'measured', label: 'Measured at Apex Honda on Nov 15, 2026', dealer: 'Apex Honda', date: '2026-11-15' },
        status: null,
        costNow: 289,
        skipCost: {
          1: { min: 289, max: 350, risk: 'Squealing; stopping distance increases.' },
          3: { min: 520, max: 680, risk: 'Metal-on-metal: rotors likely need replacing.' },
          6: { min: 750, max: 1100, risk: 'Rotors + calipers; real risk of brake failure.' },
        },
        options: [
          { id: 'oem', partsType: 'OEM', label: 'OEM Honda pads', price: 289, warranty: '12 mo / 12k mi', note: 'Factory fit and feel.' },
          { id: 'after', partsType: 'Aftermarket', label: 'Premium aftermarket', price: 219, warranty: '24 mo / 24k mi', note: 'Ceramic, low dust.' },
          { id: 'value', partsType: 'Aftermarket', label: 'Value pads', price: 169, warranty: '6 mo / 6k mi', note: 'Cheapest safe option.' },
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
        dueText: 'Overdue by 1,200 miles.',
        advice: 'Book within 2 weeks to protect the turbo.',
        milesLeft: -1200,
        daysLeft: 0,
        locked: false,
        lockReason: null,
        canDefer: true,
        // Where this finding comes from: measured, service record, or estimate.
        source: { type: 'record', label: 'From your service record at Apex Honda on May 17, 2026', dealer: 'Apex Honda', date: '2026-05-17' },
        status: null,
        costNow: 89,
        skipCost: {
          1: { min: 89, max: 89, risk: 'Small extra engine wear.' },
          3: { min: 89, max: 400, risk: 'Sludge build-up; possible turbo wear.' },
          6: { min: 400, max: 3200, risk: 'Turbo or engine damage possible.' },
        },
        options: [
          { id: 'oem', partsType: 'OEM', label: 'Honda Genuine 0W-20', price: 89, warranty: 'Dealer record', note: 'Keeps warranty history clean.' },
          { id: 'after', partsType: 'Aftermarket', label: 'Full synthetic (Mobil 1)', price: 74, warranty: 'Dealer record', note: 'Same spec, lower price.' },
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
        dueText: 'Due in about 500 miles.',
        advice: 'Safe to wait about 1 month. We’ll remind you.',
        milesLeft: 500,
        daysLeft: 30,
        locked: false,
        lockReason: null,
        canDefer: true,
        // Where this finding comes from: measured, service record, or estimate.
        source: { type: 'measured', label: 'Measured at Apex Honda on Nov 15, 2026', dealer: 'Apex Honda', date: '2026-11-15' },
        status: null,
        costNow: 39,
        skipCost: {
          1: { min: 39, max: 39, risk: 'No real change.' },
          3: { min: 39, max: 220, risk: 'Front tires wear faster; may need 2 new tires sooner.' },
          6: { min: 380, max: 520, risk: 'Front pair likely needs replacing.' },
        },
        options: [
          { id: 'oem', partsType: 'OEM', label: 'Rotation + balance', price: 59, warranty: '—', note: 'Smoother ride.' },
          { id: 'value', partsType: 'Aftermarket', label: 'Rotation only', price: 39, warranty: '—', note: 'Quick, 20 minutes.' },
        ],
      },
      {
        id: 'cabin',
        name: 'Cabin air filter',
        icon: '🌬️',
        urgency: 'low',
        safety: false,
        finding: 'Due in about 2,000 mi.',
        why: 'A dirty filter means weaker A/C and more dust and pollen inside.',
        dueText: 'Due in about 2,000 miles.',
        advice: 'Safe to wait about 3 months. We’ll remind you.',
        milesLeft: 2000,
        daysLeft: 90,
        locked: false,
        lockReason: null,
        canDefer: true,
        // Where this finding comes from: measured, service record, or estimate.
        source: { type: 'record', label: 'From your service record at Apex Honda on May 17, 2026', dealer: 'Apex Honda', date: '2026-05-17' },
        status: null,
        costNow: 45,
        skipCost: {
          1: { min: 45, max: 45, risk: 'No change.' },
          3: { min: 45, max: 45, risk: 'Slightly weaker airflow.' },
          6: { min: 45, max: 60, risk: 'Musty smell, weaker A/C.' },
        },
        options: [
          { id: 'oem', partsType: 'OEM', label: 'Honda filter', price: 45, warranty: '—', note: 'Installed by dealer.' },
          { id: 'value', partsType: 'Aftermarket', label: 'Aftermarket filter', price: 29, warranty: '—', note: 'Same fit.' },
        ],
      },
      {
        id: 'battery',
        name: '12V battery',
        icon: '🔋',
        urgency: 'low',
        safety: false,
        finding: 'In good shape. Next check in about 8 months.',
        why: 'Batteries usually last 3 to 5 years. We test it at every visit.',
        dueText: 'Next check in about 8 months.',
        advice: 'Nothing to do right now.',
        milesLeft: 8000,
        daysLeft: 240,
        locked: false,
        lockReason: null,
        canDefer: true,
        // Where this finding comes from: measured, service record, or estimate.
        source: { type: 'measured', label: 'Measured at Apex Honda on Nov 15, 2026', dealer: 'Apex Honda', date: '2026-11-15' },
        status: null,
        costNow: 0,
        skipCost: {
          1: { min: 0, max: 0, risk: 'No change.' },
          3: { min: 0, max: 0, risk: 'No change.' },
          6: { min: 0, max: 0, risk: 'No change.' },
        },
        options: [
          { id: 'check', partsType: 'Service', label: 'Free battery test', price: 0, warranty: '—', note: 'Done at your next visit.' },
        ],
      },
    ],
  },
}

export const serviceCenters = [
  { id: 'apex', name: 'Apex Honda', address: '1200 Main St', distance: '2.1 mi' },
  { id: 'prime', name: 'Prime Honda', address: '88 Oak Ave', distance: '4.6 mi' },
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
