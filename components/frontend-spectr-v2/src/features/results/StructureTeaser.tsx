// One-line teaser for the Structure card on the report's default view (brief
// §8). Sits at the END of the default tab panel — never above findings — and
// only when at least one measured arrangement check is yellow.
import { useArrangeMap } from '../arrange/api';
import { STRUCTURE_ANCHOR_ID, structureCardState, yellowChecks } from './structure-card-helpers';

import s from './StructureTeaser.module.css';

interface StructureTeaserProps {
  versionId: string | null | undefined;
  canPrepare: boolean;
  /** Switch to the Track Info tab and bring the card into view. */
  onOpen: () => void;
}

export function StructureTeaser({ versionId, canPrepare, onOpen }: StructureTeaserProps) {
  if (!versionId) return null;
  return <VersionedTeaser versionId={versionId} canPrepare={canPrepare} onOpen={onOpen} />;
}

function VersionedTeaser({ versionId, canPrepare, onOpen }: StructureTeaserProps & { versionId: string }) {
  const mapQ = useArrangeMap(versionId, { autoPrepare: canPrepare });
  const dto = mapQ.data;
  if (structureCardState(dto) !== 'ready' || !dto?.songMap) return null;
  const n = yellowChecks(dto.songMap).length;
  if (n === 0) return null;

  return (
    <a
      href={`#${STRUCTURE_ANCHOR_ID}`}
      className={s.teaser}
      onClick={(e) => {
        e.preventDefault();
        onOpen();
      }}
    >
      <span className={s.dot} aria-hidden="true" />
      <span>
        <b className={`mono ${s.count}`}>{n}</b> arrangement check{n === 1 ? '' : 's'} worth a look
      </span>
      <span className={`mono ${s.go}`}>Structure →</span>
    </a>
  );
}
