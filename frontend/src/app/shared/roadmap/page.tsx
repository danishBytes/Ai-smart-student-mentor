import type { Metadata } from 'next';
import SharedRoadmap from './SharedRoadmap';

export const metadata: Metadata = {
  title: 'Shared learning roadmap | Trialshopy',
  description: 'A read-only learning roadmap shared through an expiring link.',
  robots: { index: false, follow: false },
  referrer: 'no-referrer',
};

export default function Page() {
  return <SharedRoadmap />;
}
