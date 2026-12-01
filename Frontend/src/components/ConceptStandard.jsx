/** The Missouri standard text for one concept: the text its standards share, then each standard's
 * specific sub-expectation (`concept_description` and `parts` from GET /students/{id}/concepts). */
export default function ConceptStandard({ description, parts }) {
  const items = parts || [];
  if (!description && !items.length) return null;
  return (
    <div className="concept-standard small">
      {description && <p className="standard-stem">{description.trim()}</p>}
      {items.length > 0 && (
        <ul className="standard-items">
          {items.map((p) => (
            <li key={p.code} title={`Standard ${p.code}`}>
              {p.detail}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
