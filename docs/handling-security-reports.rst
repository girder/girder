Handling Security Reports
=========================

Vulnerabilities are reported privately through GitHub's
`private vulnerability reporting <https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability>`__
and appear as draft advisories under the repository's **Security** tab.
Each report should be fixed in GitHub's temporary private fork for that
advisory, so that nothing about the problem is visible publicly until a
fixed release exists.  This page describes that workflow, including how to do
the development in an isolated sandbox that has no access to private GitHub
repositories.

Overview
--------

1. **Triage** the draft advisory.  Confirm the problem against the code,
   decide whether it is a vulnerability, and set the severity, CWE, and
   affected versions.  Add the reporter as a collaborator if you want them to
   review or test the fix.
2. **Start a temporary private fork** from the advisory page.  GitHub creates
   a private repository named ``girder-ghsa-xxxx-xxxx-xxxx``.  Create one per
   advisory; each advisory is merged separately.
3. **Develop the fix on a branch** named after the advisory, for example
   ``ghsa-xxxx-xxxx-xxxx``, created from ``master``.  Push that branch only to
   the temporary private fork and open the pull request there via the
   **Compare & pull request** button on the advisory.
4. **Merge from the advisory page** using **Merge pull request(s)**.  This
   merges the fork's pull request into ``master`` of the public repository.
   Only one pull request per fork may target ``master``.
5. **Release** a version containing the fix and record it as the patched
   version on the advisory.  Backport to a maintenance branch first if the
   fix applies there (see below).
6. **Publish** the advisory, requesting a CVE if one is wanted.  Publishing
   deletes the temporary fork.

Working in a sandbox without private GitHub access
--------------------------------------------------

Fixes are usually developed in a disposable sandbox that has a clone of the
public repository but no credentials for the private fork.  That is fine: the
temporary fork has the same history as ``girder``, so a branch made from
``master`` in the sandbox applies to it unchanged.

* Copy the advisory text (and the reporter's proof of concept, if any) into
  the sandbox.  The sandbox is ephemeral, so nothing persists after it is torn
  down.  Keep the proof of concept out of the repository tree, or at least out
  of any commit.
* Create the fix branch from an up-to-date ``master``, add a regression test,
  and commit.
* On the host, add the private fork as a remote and push the branch there.
  Never push it to ``origin`` or to a public personal fork; a public branch,
  and the CI run it triggers, discloses the problem.

  .. code-block:: bash

      git remote add ghsa-xxxx git@github.com:girder/girder-ghsa-xxxx-xxxx-xxxx.git
      git push ghsa-xxxx ghsa-xxxx-xxxx-xxxx

* CI does not run in temporary private forks, and branch protection is not
  enforced when the advisory is merged.  Run the checks locally before pushing
  (``tox -e lint``, the relevant ``tox -e pytest -- test/...`` selection, and
  ``pre-commit run --files ...``), and treat the review in the fork as the
  only review the change gets.

What goes in the commit versus the advisory
-------------------------------------------

Commit messages become public when the advisory is merged, so describe the
behavior change plainly and reference the GHSA identifier rather than
explaining how to exploit the old behavior.  The advisory itself carries the
full description, affected and patched versions, severity, and credit for the
reporter.  Ask the reporter whether and how they want to be credited.

Backporting
-----------

If the affected range includes versions on a maintenance branch (for example
``3.x-maintenance``), cherry-pick the merged fix onto that branch after the
advisory merge, release from it, and list that release as a patched version on
the advisory as well.  Prefer backporting when the fix is small, self-contained,
and the branch still receives releases; note any version that will remain
unfixed in the advisory text.
