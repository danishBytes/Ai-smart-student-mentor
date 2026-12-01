import type { Metadata } from 'next';
import Kiosk from './Kiosk';

export const metadata: Metadata = {
  title: 'Campus kiosk | Trialshopy AI Mentor',
  description: 'Touchscreen AI mentor for campus libraries and common areas.',
  robots: { index: false, follow: false },
};

export default function Page() {
  return <Kiosk />;
}
