"""Create a tiny IFC4 model for smoke-testing BIM Inspector Server.

This is intentionally a synthetic test model, not a real building.
"""
import os
import ifcopenshell

OUT = os.path.join(os.path.dirname(__file__), "sample_wall.ifc")


def point(f, x=0.0, y=0.0, z=0.0):
    return f.create_entity("IfcCartesianPoint", Coordinates=(x, y, z))


def direction(f, x=1.0, y=0.0, z=0.0):
    return f.create_entity("IfcDirection", DirectionRatios=(x, y, z))


def axis3d(f, x=0.0, y=0.0, z=0.0, rx=1.0, ry=0.0, rz=0.0, ux=0.0, uy=0.0, uz=1.0):
    return f.create_entity(
        "IfcAxis2Placement3D",
        Location=point(f, x, y, z),
        Axis=direction(f, ux, uy, uz),
        RefDirection=direction(f, rx, ry, rz),
    )


def axis2d(f, x=0.0, y=0.0, rx=1.0, ry=0.0):
    return f.create_entity(
        "IfcAxis2Placement2D",
        Location=point(f, x, y, 0.0),
        RefDirection=direction(f, rx, ry, 0.0),
    )


def main():
    f = ifcopenshell.file(schema="IFC4")

    ctx = f.create_entity(
        "IfcGeometricRepresentationContext",
        ContextIdentifier="Body",
        CoordinateSpaceDimension=3,
        Precision=1e-05,
        WorldCoordinateSystem=axis3d(f),
    )

    project = f.create_entity(
        "IfcProject",
        GlobalId="0YvctVUKr0kugbFTf53O9L",
        Name="BIM Inspector Sample",
        Description="Synthetic smoke-test model",
        LongName="Generated for BIM Inspector Server testing",
        UnitsInContext=f.create_entity(
            "IfcUnitAssignment",
            Units=[
                f.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Name="METRE"),
                f.create_entity("IfcSIUnit", UnitType="AREAUNIT", Name="SQUARE_METRE"),
                f.create_entity("IfcSIUnit", UnitType="VOLUMEUNIT", Name="CUBIC_METRE"),
            ],
        ),
    )

    site = f.create_entity(
        "IfcSite",
        GlobalId="1YvctVUKr0kugbFTf53O9M",
        Name="Sample Site",
        ObjectPlacement=f.create_entity(
            "IfcLocalPlacement", RelativePlacement=axis3d(f)
        ),
    )
    building = f.create_entity(
        "IfcBuilding",
        GlobalId="2YvctVUKr0kugbFTf53O9N",
        Name="Sample Building",
        ObjectPlacement=f.create_entity(
            "IfcLocalPlacement", RelativePlacement=axis3d(f)
        ),
    )
    storey = f.create_entity(
        "IfcBuildingStorey",
        GlobalId="3YvctVUKr0kugbFTf53O9O",
        Name="Ground Floor",
        Elevation=0.0,
        ObjectPlacement=f.create_entity(
            "IfcLocalPlacement", RelativePlacement=axis3d(f)
        ),
    )

    f.create_entity("IfcRelAggregates", GlobalId="4YvctVUKr0kugbFTf53O9P", RelatingObject=project, RelatedObjects=[site])
    f.create_entity("IfcRelAggregates", GlobalId="5YvctVUKr0kugbFTf53O9Q", RelatingObject=site, RelatedObjects=[building])
    f.create_entity("IfcRelAggregates", GlobalId="6YvctVUKr0kugbFTf53O9R", RelatingObject=building, RelatedObjects=[storey])

    # Wall at the origin; slab below it. GUIDs are fixed but unique.
    wall = f.create_entity(
        "IfcWall",
        GlobalId="7YvctVUKr0kugbFTf53O90",
        Name="Exterior Wall",
        ObjectPlacement=f.create_entity("IfcLocalPlacement", RelativePlacement=axis3d(f)),
        Representation=f.create_entity(
            "IfcProductDefinitionShape",
            Representations=[
                f.create_entity(
                    "IfcShapeRepresentation",
                    ContextOfItems=ctx,
                    RepresentationIdentifier="Body",
                    Items=[
                        f.create_entity(
                            "IfcExtrudedAreaSolid",
                            SweptArea=f.create_entity(
                                "IfcRectangleProfileDef",
                                ProfileType="AREA",
                                ProfileName="Wall",
                                Position=axis2d(f),
                            XDim=0.2,
                            YDim=3.0,
                            ),
                            Position=axis3d(f),
                            ExtrudedDirection=direction(f, 0, 0, 1),
                            Depth=3.0,
                        )
                    ],
                )
            ],
        ),
    )

    slab = f.create_entity(
        "IfcSlab",
        GlobalId="7YvctVUKr0kugbFTf53O91",
        Name="Slab",
        ObjectPlacement=f.create_entity("IfcLocalPlacement", RelativePlacement=axis3d(f, 0, 0, -0.2)),
        Representation=f.create_entity(
            "IfcProductDefinitionShape",
            Representations=[
                f.create_entity(
                    "IfcShapeRepresentation",
                    ContextOfItems=ctx,
                    RepresentationIdentifier="Body",
                    Items=[
                        f.create_entity(
                            "IfcExtrudedAreaSolid",
                            SweptArea=f.create_entity(
                                "IfcRectangleProfileDef",
                                ProfileType="AREA",
                                ProfileName="Slab",
                                Position=axis2d(f),
                                XDim=5.0,
                                YDim=5.0,
                            ),
                            Position=axis3d(f),
                            ExtrudedDirection=direction(f, 0, 0, 1),
                            Depth=0.2,
                        )
                    ],
                )
            ],
        ),
    )

    f.create_entity(
        "IfcRelContainedInSpatialStructure",
        GlobalId="8YvctVUKr0kugbFTf53O92",
        RelatingStructure=storey,
        RelatedElements=[wall, slab],
    )

    f.write(OUT)
    print(OUT)


if __name__ == "__main__":
    main()