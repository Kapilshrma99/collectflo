import { Copy } from 'lucide-react';
import { inputClass } from '../../components/styles';
import { useToast } from '../../components/toastContext';
import { Button } from '../../components/ui';
import { copyText } from '../../lib/clipboard';
import type { Invited } from '../../lib/types';

export function InviteResult({ invited, onClose }: { invited: Invited; onClose: () => void }) {
  const toast = useToast();
  const link = invited.invite_url;
  return (
    <div className="space-y-3">
      {link ? (
        <>
          <p>
            Share this link with {invited.email}. It works once, for 7 days, and whoever opens it chooses the
            password.
          </p>
          <div className="flex gap-2">
            <input
              readOnly
              aria-label="Invitation link"
              className={inputClass}
              value={link}
              onFocus={(e) => e.target.select()}
            />
            <Button
              onClick={() =>
                void copyText(link).then((ok) =>
                  ok ? toast.success('Link copied') : toast.error('Copy failed. Select the link and copy it.'),
                )
              }
            >
              <Copy className="size-4" aria-hidden /> Copy
            </Button>
          </div>
          {invited.emailed && <p className="text-muted">The invitation was also emailed to them.</p>}
        </>
      ) : invited.emailed ? (
        <p>An invitation was emailed to {invited.email}. They have access once they accept it.</p>
      ) : (
        <p role="alert" className="rounded border border-warning bg-amber-50 px-3 py-2 text-warning">
          Email delivery is not configured, so {invited.email} cannot accept the invitation yet. Ask whoever
          runs this server to set up email, then send a new invitation from this page.
        </p>
      )}
      <div className="flex justify-end">
        <Button onClick={onClose}>Done</Button>
      </div>
    </div>
  );
}
