// Included at the start of every script. The previous script can be interrupted at any moment,
// so nothing can be assumed about the state it left: everything the scripts change has to be
// reset here.

// Use it instead of core.wait(). Stellarium does not cancel the timer of a wait when a script
// is interrupted: it goes off later and ends a wait of the next script too early
function wait(seconds)
{
	var end = new Date().getTime() + 1000 * seconds;
	var left = seconds;
	do
	{
		core.wait(left);
		left = (end - new Date().getTime()) / 1000;
	}
	while (left > 0.002);
}

// Global variables survive until Stellarium is closed: the first script saves the initial
// state, and the next ones go back to it
if (typeof canismajor_start === "undefined")
{
	canismajor_start = {
		place: core.getObserverLocationInfo(),
		landscape: LandscapeMgr.getCurrentLandscapeID()
	};
	if (core.isModuleLoaded("MeteorShowers"))
	{
		canismajor_start.meteors = MeteorShowers.getEnableMarker();
	}
	if (core.isModuleLoaded("Satellites"))
	{
		canismajor_start.satellites = Satellites.getFlagHintsVisible();
		canismajor_start.satellite_labels = Satellites.getFlagLabelsVisible();
	}
	if (core.isModuleLoaded("Exoplanets"))
	{
		canismajor_start.exoplanet_names = Exoplanets.getFlagShowExoplanetsDesignations();
	}
}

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
if (core.isModuleLoaded("Satellites"))
{
	Satellites.setFlagVFMagnitude(false);
	Satellites.setFlagHintsVisible(canismajor_start.satellites);
	Satellites.setFlagLabelsVisible(canismajor_start.satellite_labels);
}
// Settings changed by the close up of the space station. Stellarium remembers them, so
// they have to be reset if the script was interrupted.
if (typeof SolarSystem.setFlagMinorBodyScale === "function")
{
	SolarSystem.setFlagMinorBodyScale(false);
	SolarSystem.setFlagLightTravelTime(true);
	StelSkyDrawer.setFlagPlanetMagnitudeLimit(false);
}
// The planet tours turn these off for a moment
StarMgr.setFlagStars(true);
SolarSystem.setFlagPlanets(true);
MilkyWay.setFlagShow(true);
StelSkyDrawer.setAbsoluteStarScale(1.0);
// Left by the script of the Starry Night if it was interrupted
ScreenImageMgr.deleteAllImages();
// With a duration of 0 it would not stop a movement that has not finished
StelMovementMgr.moveViewport(0, 0, 0.01);
// Left by the tour of the exoplanets if it was interrupted
if (core.isModuleLoaded("Exoplanets"))
{
	Exoplanets.setFlagShowExoplanets(false);
	Exoplanets.setFlagShowExoplanetsDesignations(canismajor_start.exoplanet_names);
}
if (core.isModuleLoaded("MeteorShowers"))
{
	MeteorShowers.setEnableMarker(canismajor_start.meteors);
}
SolarSystem.setFlagOrbits(false);
SolarSystem.setFlagIsolatedOrbits(true);
SolarSystem.setFlagPlanetsOrbits(false);
SolarSystem.setFlagPlanetsOrbitsOnly(false);

// Back home and to the present. The landscape goes first, it could change the location
core.selectObjectByName("", false);
if (LandscapeMgr.getCurrentLandscapeID() != canismajor_start.landscape)
{
	LandscapeMgr.setCurrentLandscapeID(canismajor_start.landscape);
}
core.setObserverLocation(canismajor_start.place["longitude"], canismajor_start.place["latitude"],
	canismajor_start.place["altitude"], 0, canismajor_start.place["location"],
	canismajor_start.place["planet"]);
core.setDate("now");
wait(0.1);
