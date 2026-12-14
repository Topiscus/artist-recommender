*** Settings ***
Documentation       Automated tests for the artist recommender.
...
...                 UI tests drive the running app in a browser and take screenshots.
...                 Logic tests call the app's Python code directly (no browser).
...                 Naming: TC-xx automates SquashTM test case TC-xx; BUG-x is a regression test
...                 for that bug in the bug report; AT-xx is a new test that exists only here.
...
...                 Tests tagged known-bug check the CORRECT behaviour for a bug that is
...                 still open, so they fail until the bug is fixed.
...
...                 Before running: start the app with  streamlit run app.py
...                 Run from the project folder:
...                 robot --outputdir results --skiponfailure known-bug tests/test_1.robot
Library             Browser    run_on_failure=None    # failure screenshots are taken in End Test, named after the test
Library             Collections
Library             RecommenderLibrary.py

Suite Setup         Start Testing
Suite Teardown      Finish Testing
Test Teardown       End Test


*** Variables ***
${URL}          http://localhost:8501
${HEADLESS}     ${True}
# Look the app starts in for every browser test: Plain, Terminal or Vaporwave.
${LOOK}         Plain
# Pause before every browser action, e.g. 0.5s, to follow the run by eye.
${SLOWMO}       0s
# ${True} records a video of every browser test into <outputdir>/browser/video.
${VIDEO}        ${False}
# Leave empty to use the browser installed by "rfbrowser init".
${CHROME}       ${None}

# Page elements (Streamlit adds a st-key-<key> class to each keyed widget)
${APP}              [data-testid="stApp"]
${LIKES}            .st-key-likes
${DISLIKES}         .st-key-dislikes
${SEARCH}           .st-key-search
${LIKE_CHIPS}       .st-key-likes [data-tag]
${DISLIKE_CHIPS}    .st-key-dislikes [data-tag]
${POPUP_BUTTON}     button:has-text("show again")


*** Test Cases ***
TC-00 App Opens With Clean Profile
    [Documentation]    TC-00 (shared setup in SquashTM): the app loads with empty picks in the chosen look.
    [Tags]    ui    smoke    TC-00
    Open App With Clean Profile
    Get Element Count    ${LIKE_CHIPS}    ==    0
    Get Element Count    ${DISLIKE_CHIPS}    ==    0
    Get Text    [data-testid="stRadio"] >> nth=0 >> label:has(input:checked)    ==    ${LOOK}
    Take Screenshot    filename=TC-00_app_opened

TC-01 Add And Remove Liked And Disliked Artists
    [Documentation]    TC-01: likes and dislikes can be added and removed through search.
    [Tags]    ui    TC-01    REQ-01
    Open App With Clean Profile
    Add Artist    likes    Radiohead
    Add Artist    likes    Björk
    Add Artist    dislikes    Metallica
    Take Screenshot    filename=TC-01_1_picks_added
    Click    ${LIKES} >> [aria-label="Remove Björk"]
    Wait For Elements State    ${LIKES} >> [aria-label="Remove Björk"]    detached
    Get Element Count    ${LIKE_CHIPS}    ==    1
    Get Text    ${LIKE_CHIPS}    ==    Radiohead
    Take Screenshot    filename=TC-01_2_like_removed

TC-02 Clear Resets All Picks
    [Documentation]    TC-02: Clear empties both lists and returns to the start screen.
    [Tags]    ui    TC-02    REQ-01
    Open App With Clean Profile
    Add Artist    likes    Radiohead
    Add Artist    dislikes    Metallica
    Click    ${APP} >> button:has-text("Clear")
    Wait For Elements State    ${LIKE_CHIPS}    detached
    Wait For Elements State    ${DISLIKE_CHIPS}    detached
    Sleep    2s    # the picks must STAY empty after the app has finished updating
    Get Element Count    ${LIKE_CHIPS}    ==    0    message=Likes came back after Clear
    Get Element Count    ${DISLIKE_CHIPS}    ==    0    message=Dislikes came back after Clear
    Take Screenshot    filename=TC-02_1_fields_cleared
    Open Tab    Recommendations
    Wait For Elements State    text=Not sure where to start?    visible
    Take Screenshot    filename=TC-02_2_start_screen

TC-05 Recommendations Appear For Liked Artists
    [Documentation]    TC-05, step 1 only: with likes, the Recommendations tab shows a Safe bets list.
    [Tags]    ui    TC-05    REQ-03
    Open App With Clean Profile
    Add Artist    likes    Radiohead
    Add Artist    likes    Björk
    Open Tab    Recommendations
    Wait For Elements State    text=Safe bets for you    visible    timeout=60s
    Take Screenshot    filename=TC-05_recommendations

TC-11 Artist Panel Adds A Like
    [Documentation]    TC-11: an artist found by search can be liked from the side panel.
    [Tags]    ui    TC-11    REQ-06
    Open App With Clean Profile
    Choose Option    ${SEARCH}    Miles Davis
    Wait For Elements State    ${APP} >> h3:has-text("Miles Davis")    visible
    Take Screenshot    filename=TC-11_1_artist_panel
    Click    ${APP} >> .st-key-panel_up button >> visible=true
    Wait For Elements State    ${LIKE_CHIPS} >> text=Miles Davis    visible
    Take Screenshot    filename=TC-11_2_liked_from_panel

TC-03 Own Picks Are Never Recommended
    [Documentation]    TC-03: liked and disliked artists never appear in any mode's 50 results.
    [Tags]    logic    TC-03    REQ-02
    @{likes}=    Create List    Radiohead    Björk
    @{dislikes}=    Create List    Metallica
    FOR    ${mode}    IN    Safe bets    Deep cuts    Wildcards
        ${recs}=    Get Recommendations    ${likes}    ${dislikes}    mode=${mode}    count=50
        ${names}=    Artist Names    ${recs}
        Length Should Be    ${names}    50
        FOR    ${picked}    IN    @{likes}    @{dislikes}
            List Should Not Contain Value    ${names}    ${picked}    ${mode} recommended ${picked}
        END
    END

AT-01 Own Picks Never Recommended For 30 Random Profiles
    [Documentation]    New automated test (no SquashTM case): TC-03's rule checked on 30 random profiles
    ...                of 3 likes and 1 dislike, in all modes, plus no duplicate artists in any list.
    [Tags]    logic    AT-01    REQ-02
    FOR    ${seed}    IN RANGE    30
        ${artists}=    Random Artists    4    ${seed}
        ${likes}=    Get Slice From List    ${artists}    0    3
        ${dislikes}=    Get Slice From List    ${artists}    3
        FOR    ${mode}    IN    Safe bets    Deep cuts    Wildcards
            ${recs}=    Get Recommendations    ${likes}    ${dislikes}    mode=${mode}    count=50
            ${names}=    Artist Names    ${recs}
            List Should Not Contain Duplicates    ${recs}
            FOR    ${picked}    IN    @{artists}
                List Should Not Contain Value    ${names}    ${picked}    seed ${seed}, ${mode}
            END
        END
    END

TC-12 Journey Links Two Artists
    [Documentation]    TC-12: a journey starts and ends at the chosen artists, with the chosen number of stops.
    [Tags]    logic    TC-12    REQ-07
    FOR    ${stops}    IN    5    10
        ${path}=    Get Journey    Radiohead    Miles Davis    ${stops}
        ${names}=    Artist Names    ${path}
        ${expected}=    Evaluate    ${stops} + 2
        Length Should Be    ${names}    ${expected}
        Should Be Equal    ${names}[0]    Radiohead
        Should Be Equal    ${names}[-1]    Miles Davis
        List Should Not Contain Duplicates    ${path}
    END

BUG-1 Popularity Slider Changes Deep Cuts
    [Documentation]    Regression test for BUG-1. Fails until the bug is fixed.
    [Tags]    logic    known-bug    BUG-1    REQ-03
    @{likes}=    Create List    Radiohead    Björk
    ${popular}=    Get Recommendations    ${likes}    mode=Deep cuts    niche=-1.0
    ${niche}=    Get Recommendations    ${likes}    mode=Deep cuts    niche=1.0
    Should Not Be Equal    ${popular}    ${niche}    Popular <-> niche has no effect in Deep cuts

BUG-2 Artist Cannot Be Liked And Disliked At Once
    [Documentation]    Regression test for BUG-2. Fails until the bug is fixed.
    [Tags]    ui    known-bug    BUG-2    REQ-01
    Open App With Clean Profile
    Add Artist    likes    Radiohead
    Choose Option    ${DISLIKES}    Radiohead
    Sleep    2s    # give the app time to rerun
    Take Screenshot    filename=BUG-2_same_artist_in_both_fields
    Get Element Count    ${DISLIKE_CHIPS} >> text=Radiohead    ==    0
    ...    message=Radiohead is in both You like and You dislike

BUG-3 Bands And Groups Filter Returns Only Groups
    [Documentation]    Regression test for BUG-3. Fails until the bug is fixed.
    [Tags]    logic    known-bug    BUG-3    REQ-04
    @{likes}=    Create List    Hans Zimmer    Ludovico Einaudi
    ${recs}=    Get Recommendations    ${likes}    count=50    artist_type=Bands and groups
    ${kinds}=    Artist Kinds    ${recs}
    FOR    ${kind}    IN    @{kinds}
        Should Be Equal    ${kind}    Group    Non-group artist in "Bands and groups" results
    END


*** Keywords ***
Start Testing
    Back Up Saved Profile
    New Browser    chromium    headless=${HEADLESS}    executablePath=${CHROME}    slowMo=${SLOWMO}
    Set Browser Timeout    30s

Finish Testing
    Close Browser    ALL
    Restore Saved Profile

End Test
    [Documentation]    If a browser test failed, keep a screenshot named after it; then close its browser context.
    IF    '${TEST STATUS}' == 'FAIL' and 'ui' in @{TEST TAGS}
        ${id}=    Evaluate    """${TEST NAME}""".split()[0]
        Take Screenshot    filename=${id}_failure
    END
    Close Context    ALL

Open App With Clean Profile
    [Documentation]    Fresh browser context = fresh app session with no saved picks.
    Reset Saved Profile
    IF    ${VIDEO}
        New Context    viewport={'width': 1400, 'height': 1000}
        ...    recordVideo={'dir': 'video', 'size': {'width': 1400, 'height': 1000}}
    ELSE
        New Context    viewport={'width': 1400, 'height': 1000}
    END
    New Page    ${URL}
    Wait For Elements State    ${LIKES}    visible    timeout=90s
    Dismiss Streamlit Pop-up

Dismiss Streamlit Pop-up
    [Documentation]    Newer Streamlit versions may show a "Help agents write better apps" box in the
    ...                top-right corner, over the Clear button. Close it if it appears; carry on if not.
    Sleep    2s    # give the pop-up time to appear; counting below never fails, so no red lines in the log
    ${shown}=    Get Element Count    ${POPUP_BUTTON}
    IF    ${shown} > 0
        Click    ${POPUP_BUTTON}
        Wait For Elements State    ${POPUP_BUTTON}    detached    timeout=5s
    END

Add Artist
    [Arguments]    ${field}    ${artist}
    ${box}=    Set Variable If    '${field}' == 'likes'    ${LIKES}    ${DISLIKES}
    Choose Option    ${box}    ${artist}
    Wait For Elements State    ${box} >> [aria-label="Remove ${artist}"]    visible

Choose Option
    [Documentation]    Type into a search field and click the option that matches exactly.
    [Arguments]    ${field}    ${artist}
    Fill Text    ${field} >> input    ${artist}
    Click    [role="option"] >> text="${artist}"
    Keyboard Key    press    Escape

Open Tab
    [Arguments]    ${name}
    Click    [data-testid="stTab"] >> text=${name}

