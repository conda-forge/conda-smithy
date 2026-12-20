$PROJECT = $GITHUB_REPO = 'conda-smithy'
$GITHUB_ORG = 'conda-forge'

# Tagging, building and publishing the release is done by
# .github/workflows/release.yml; rever only collates AUTHORS and news/.
$ACTIVITIES = ['authors', 'changelog']

$AUTHORS_FILENAME = 'AUTHORS.rst'
$CHANGELOG_FILENAME = 'CHANGELOG.rst'
$CHANGELOG_TEMPLATE = 'TEMPLATE.rst'
