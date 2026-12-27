pragma ComponentBehavior: Bound
// The GPU side of the background (see background.py): a still picture, two video layers for the crossfade, the tone curve
// that keeps text readable, and the light around the pointer. Python only sets the properties of the root item.
import QtQuick
import QtMultimedia

Rectangle {
    id: root
    property alias sinkA: videoA.videoSink
    property alias sinkB: videoB.videoSink
    property real mixA: 0
    property real mixB: 0
    property bool topB: false
    property string backdrop: ""
    property real limit: 1.5            // strength of the tone curve (contrast.required_limit)
    property color tint: "white"       // accent colour for the brightest areas
    property bool curve: true
    property real veil: 0.6             // plain darkening, only used if the shader cannot run
    property string glow: ""
    property real glowSize: 640
    property real glowX: -1000
    property real glowY: -1000
    property real glowStrength: 0
    color: "#050509"
    clip: true

    Item {
        id: picture
        anchors.fill: parent
        layer.enabled: root.curve
        layer.effect: ShaderEffect {
            property real limit: root.limit
            property color tint: root.tint
            fragmentShader: "BlackHoleCurve.frag.qsb"
            onStatusChanged: if (status === ShaderEffect.Error) root.curve = false
        }

        Image {
            anchors.fill: parent
            source: root.backdrop
            cache: false
            fillMode: Image.PreserveAspectCrop
            visible: root.backdrop !== "" && root.mixA < 1 && root.mixB < 1
        }
        VideoOutput {
            id: videoA
            objectName: "videoA"          // background.py looks the two layers up by name
            anchors.fill: parent
            fillMode: VideoOutput.PreserveAspectCrop
            opacity: root.mixA
            visible: opacity > 0
            z: root.topB ? 1 : 2
        }
        VideoOutput {
            id: videoB
            objectName: "videoB"
            anchors.fill: parent
            fillMode: VideoOutput.PreserveAspectCrop
            opacity: root.mixB
            visible: opacity > 0
            z: root.topB ? 2 : 1
        }
    }
    Rectangle {
        anchors.fill: parent
        color: root.color
        opacity: root.veil
        visible: !root.curve
    }
    Rectangle {                         // shade behind the title bar and the page titles, which are not on glass
        width: parent.width
        height: 190
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#b0050509" }
            GradientStop { position: 0.6; color: "#78050509" }
            GradientStop { position: 1.0; color: "#00050509" }
        }
    }
    Image {
        source: root.glow
        cache: false
        width: root.glowSize
        height: root.glowSize
        x: root.glowX - width / 2
        y: root.glowY - height / 2
        opacity: root.glowStrength
        visible: root.glowStrength > 0.004
    }
}
