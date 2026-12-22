import { useState } from "react";
import "./images.css";

// Pictures that belong to the records an answer used. The links are short-lived (the server signs them
// each time), so a picture that fails to load is simply hidden instead of showing a broken icon.
// The caption is kept only as the picture's alt text (for screen readers); it is not shown on screen.
export default function AnswerImages({ images }) {
  const [failed, setFailed] = useState([]);
  const shown = (images || []).filter((image) => image.url && !failed.includes(image.file));
  if (shown.length === 0) return null;
  return (
    <div className="answer-images">
      {shown.map((image) => (
        <a key={image.file} className="answer-image" href={image.url} target="_blank" rel="noopener noreferrer" title="Open full size">
          <img
            src={image.url}
            alt={image.caption || "Photo from the knowledge base"}
            loading="lazy"
            onError={() => setFailed((current) => [...current, image.file])}
          />
        </a>
      ))}
    </div>
  );
}
