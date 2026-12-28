import sys,json,pathlib
work=pathlib.Path(sys.argv[1])
meta=work/'containment/metadata.json'
obj=json.loads(meta.read_text())
obj['KPlugin']['Id']='org.denamiel.aspirateurrobot.qacontainment'
obj['KPlugin']['Name']='Aspirateur Robot KDE QA desktop containment'
meta.write_text(json.dumps(obj))
main=work/'containment/contents/ui/main.qml'
s=main.read_text()
needle='ContainmentItem {\n    id: root'
assert s.count(needle)==1
s=s.replace(needle,needle+'''
    Item {
        id: qaWallpaper
        anchors.fill: parent
        z: -10000
        Rectangle { anchors.fill: parent; color: "black" }
        Repeater {
            model: Math.ceil(qaWallpaper.width/8)
            Rectangle { required property int index; x: index*8; width:4; height:qaWallpaper.height; color:"white" }
        }
    }
    Timer {
        interval: 1000; running: true; repeat: false
        onTriggered: {
            Plasmoid.containment.wallpaperGraphicsObject=qaWallpaper
            console.info("ASPIRATEUR_QA wallpaper assigned",Plasmoid.containment.wallpaperGraphicsObject===qaWallpaper)
        }
    }
''')
main.write_text(s)
config=work/'widget/contents/config/main.xml'
s=config.read_text().replace('<entry name="backgroundMode" type="Int"><default>0','<entry name="backgroundMode" type="Int"><default>2')
config.write_text(s)
main=work/'widget/contents/ui/main.qml'
s=main.read_text()
needle='        ColumnLayout {\n            id: view'
assert s.count(needle)==1
# Only instrument the temporary applet, never the distributed source.
instrument='''
        Timer {
            interval: 1500; running: true; repeat:true; property int phase:0
            onTriggered: {
                if (!glass.requested) return
                if (!glass.graphicsAvailable) {
                    if (root.wallpaperItem && !glass.ready && Plasmoid.backgroundHints===PlasmaCore.Types.DefaultBackground)
                        console.info("ASPIRATEUR_QA fallback",true)
                    stop()
                    return
                }
                if (!glass.ready || !root.glassReady) return
                if (phase===0) {
                    Plasmoid.configuration.blurStrength=0
                    phase=1
                } else if (phase===1) {
                    phase=2
                    glass.grabToImage(result => {
                        console.info("ASPIRATEUR_QA sharp",result.saveToFile(SHARP))
                        Plasmoid.configuration.blurStrength=100
                    })
                } else if (phase===2) {
                    phase=3
                    glass.grabToImage(result => { console.info("ASPIRATEUR_QA blurred",result.saveToFile(BLURRED)) })
                    stop()
                }
            }
        }
'''
instrument=instrument.replace('SHARP',json.dumps(str(work/'sharp.png'))).replace('BLURRED',json.dumps(str(work/'blurred.png')))
# Verify settings aliases and preserve the original commands. No helper or real device is required.
instrument += """
        Component { id: settingsPage; ConfigGeneral {} }
        Timer {
            interval: 500; running: true; repeat: false
            onTriggered: {
                var object=settingsPage.createObject(root,{visible:false})
                if (object) {
                    object.cfg_backgroundMode=2
                    object.cfg_blurStrength=55
                    if (object.cfg_backgroundMode===2 && object.cfg_blurStrength===55)
                        console.info("ASPIRATEUR_QA configuration true")
                    var correct=true
                    for (const value of [0, 55, 100]) {
                        object.cfg_blurStrength=value
                        if (object.cfg_blurStrength!==value || object.displayedBlurPercentage!==value+" %")
                            correct=false
                    }
                    if (correct) console.info("ASPIRATEUR_QA percentage true")
                    object.destroy()
                }
                if (refreshButton.detailText===controller.message)
                    console.info("ASPIRATEUR_QA tooltip true")
                compactLayoutTest.start()
            }
        }
        Timer {
            id: compactLayoutTest
            interval: 500; repeat: true; property int phase: 0; property real initialHeight:0
            onTriggered: {
                if (phase===0) {
                    initialHeight=cardWrapper.Layout.minimumHeight
                    if (initialHeight>=view.implicitHeight && view.children.length>0)
                        console.info("ASPIRATEUR_QA compact true",initialHeight)
                    view.request("start","Démarrer")
                    phase=1
                } else if (phase===1) {
                    if (cardWrapper.Layout.minimumHeight>initialHeight && view.requestedAction==="start")
                        console.info("ASPIRATEUR_QA confirmation true",cardWrapper.Layout.minimumHeight)
                    view.requestedAction=""
                    stop()
                }
            }
        }
"""
main.write_text(s.replace(needle,instrument+needle))
