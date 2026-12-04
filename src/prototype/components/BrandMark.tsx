import { asset } from '../data/model';

export function BrandMark() {
  return <img src={asset('branding/bstom-wordmark.webp')} alt="BSTOM" className="brand-wordmark" width={720} height={192} draggable={false} />;
}
