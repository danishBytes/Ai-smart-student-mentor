export default function Loading() {
  return <div role="status" className="student-loading"><span><span className="student-spinner" />Loading your dashboard…</span><span className="skeleton mt-4" style={{ width: '60%' }} aria-hidden="true" /><span className="skeleton mt-2" style={{ width: '40%' }} aria-hidden="true" /></div>;
}
