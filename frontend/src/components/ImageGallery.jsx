import { useEffect, useState } from 'react';

function ImageGallery({ photos = [], title, compact = false }) {
  const [openIndex, setOpenIndex] = useState(null);

  useEffect(() => {
    if (openIndex === null) return undefined;
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') setOpenIndex(null);
      if (event.key === 'ArrowRight') setOpenIndex((index) => (index + 1) % photos.length);
      if (event.key === 'ArrowLeft') setOpenIndex((index) => (index - 1 + photos.length) % photos.length);
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [openIndex, photos.length]);

  if (!photos.length) return null;

  return (
    <>
      {compact ? (
        <div className="property-image-thumbnails" aria-label={`${title} photos`}>
          {photos.map((photo, index) => <button className="property-image-thumbnail" key={photo.id || photo.url} type="button" onClick={() => setOpenIndex(index)} aria-label={`View ${title} image ${index + 1}`}>
            <img src={photo.url} alt={`${title} view ${index + 1}`} />
          </button>)}
        </div>
      ) : (
        <div className="property-image-gallery">
          <button className="property-gallery-cover" type="button" onClick={() => setOpenIndex(0)} aria-label={`View ${title} image 1 of ${photos.length}`}>
            <img src={photos[0].url} alt={`${title} view 1`} />
            <span className="property-gallery-counter">View photos · {photos.length}</span>
          </button>
          {photos.length > 1 && <div className="property-gallery-strip">{photos.slice(1).map((photo, index) => <button key={photo.id || photo.url} type="button" onClick={() => setOpenIndex(index + 1)} aria-label={`View ${title} image ${index + 2}`}>
            <img src={photo.url} alt={`${title} view ${index + 2}`} />
          </button>)}</div>}
        </div>
      )}
      {openIndex !== null && <div className="image-lightbox" role="dialog" aria-modal="true" aria-label={`${title} image gallery`} onClick={() => setOpenIndex(null)}>
        <button className="image-lightbox-close" type="button" aria-label="Close image viewer" onClick={() => setOpenIndex(null)}>×</button>
        {photos.length > 1 && <button className="image-lightbox-nav image-lightbox-previous" type="button" aria-label="Previous image" onClick={(event) => { event.stopPropagation(); setOpenIndex((index) => (index - 1 + photos.length) % photos.length); }}>‹</button>}
        <figure className="image-lightbox-content" onClick={(event) => event.stopPropagation()}>
          <img src={photos[openIndex].url} alt={`${title} view ${openIndex + 1}`} />
          <figcaption>{title} · Image {openIndex + 1} of {photos.length}</figcaption>
        </figure>
        {photos.length > 1 && <button className="image-lightbox-nav image-lightbox-next" type="button" aria-label="Next image" onClick={(event) => { event.stopPropagation(); setOpenIndex((index) => (index + 1) % photos.length); }}>›</button>}
      </div>}
    </>
  );
}

export default ImageGallery;
