core.clear("starchart");
core.setGuiVisible(false);

GridLinesMgr.setFlagEquatorGrid(false);
NebulaMgr.setFlagHints(false);

//ConstellationMgr.setConstellationDisplayStyle(1); // native style

ConstellationMgr.deselectConstellations();

ConstellationMgr.setFlagArt(false);
ConstellationMgr.setFlagBoundaries(false);
ConstellationMgr.setFlagLines(false);
ConstellationMgr.setFlagLabels(false);
ConstellationMgr.setFlagIsolateSelected(true);
ConstellationMgr.setArtIntensity(0.6);
ConstellationMgr.setConstellationLineThickness(1);
SolarSystem.setFlagLabels(false);
GridLinesMgr.setFlagEclipticLine(false);

StarMgr.setFlagLabels(false);
LandscapeMgr.setFlagLandscape(false);
LandscapeMgr.setFlagCardinalPoints(false);

core.setSkyCulture("modern");
StelMovementMgr.setFlagTracking(false);
// Deselecting a tracked object (e.g. clicking on the sky) locks the view on its
// equatorial position, so the view keeps turning with the sky when time runs.
if (typeof StelMovementMgr.setFlagLockEquPos === "function")
{
	StelMovementMgr.setFlagLockEquPos(false);
}

MarkerMgr.deleteAllMarkers();
core.setMountMode("azimuthal");
LabelMgr.deleteAllLabels();
core.setTimeRate(1);
if (typeof GridLinesMgr.setFlagUmbraCircle === "function")
{
	GridLinesMgr.setFlagUmbraCircle(false);
	GridLinesMgr.setFlagPenumbraCircle(false);
}
