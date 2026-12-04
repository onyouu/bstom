import { useId } from 'react';
import { asset } from '../data/model';

// Only a display mask around the lettering of the supplied raster artwork.
export function BrandMark() {
  const id = useId().replace(/:/g, '');
  return <svg viewBox="130 315 1000 255" role="img" aria-label="BSTOM" className="brand-wordmark">
    <defs><clipPath id={id}><path d="M135 390 Q140 360 211 347 L292 336 Q335 347 352 378 L355 380 Q341 336 409 328 L483 332 Q515 332 520 358 Q526 316 606 317 L650 318 Q696 325 698 359 Q759 321 802 346 L836 378 Q867 339 911 349 Q947 352 976 397 Q1005 347 1043 354 L1071 369 Q1067 399 1108 414 L1125 499 L1120 570 L130 570 Z" /></clipPath></defs>
    <image href={asset('branding/bstom-logo.png')} width="1284" height="653" clipPath={`url(#${id})`} />
  </svg>;
}
