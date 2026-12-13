import { useEffect, useState } from 'react';
import { apiBlob } from '../api';

function PropertyPhoto({ photo, alt, className, ...imageProps }) {
  const [src, setSrc] = useState('');

  useEffect(() => {
    let cancelled = false;
    let objectUrl = '';
    setSrc('');

    if (!photo?.id) return undefined;

    apiBlob(`/property-media/${photo.id}/content/`)
      .then((blob) => {
        objectUrl = URL.createObjectURL(blob);
        if (!cancelled) setSrc(objectUrl);
        else URL.revokeObjectURL(objectUrl);
      })
      .catch(() => {
        if (!cancelled) setSrc('');
      });

    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [photo?.id]);

  if (!src) return null;
  return <img className={className} src={src} alt={alt} {...imageProps} />;
}

export default PropertyPhoto;
