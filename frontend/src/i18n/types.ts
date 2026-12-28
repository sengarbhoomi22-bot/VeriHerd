/**
 * TypeScript types for i18n translation system
 */

export type Language = "en" | "hi" | "mr";

export interface LanguageOption {
  code: Language;
  label: string;
  nativeLabel: string;
}

export interface TranslationKeys {
  // Common
  common: {
    loading: string;
    error: string;
    success: string;
    save: string;
    cancel: string;
    delete: string;
    edit: string;
    view: string;
    close: string;
    back: string;
    next: string;
    submit: string;
    search: string;
    filter: string;
    export: string;
    import: string;
    refresh: string;
    clear: string;
    apply: string;
    confirm: string;
    noData: string;
    loadingData: string;
    errorLoadingData: string;
    selectOption: string;
    required: string;
    optional: string;
  };

  // Brand
  brand: {
    name: string;
    subtitle: string;
    fullName: string;
    description: string;
  };

  // Navigation
  nav: {
    today: string;
    welfare: string;
    breeding: string;
    calfCare: string;
    animals: string;
    recovery: string;
    smartShed: string;
    traceability: string;
    reports: string;
    settings: string;
    dailyOps: string;
    operations: string;
    skipToMain: string;
  };

  // Authentication
  auth: {
    signIn: string;
    signOut: string;
    email: string;
    password: string;
    forgotPassword: string;
    rememberMe: string;
    noAccount: string;
    haveAccount: string;
    createAccount: string;
    verifyingSession: string;
    signOutConfirm: string;
    accountMenu: string;
    settings: string;
  };

  // Header/Topbar
  header: {
    openMenu: string;
    closeMenu: string;
    expandSidebar: string;
    collapseSidebar: string;
    selectFarm: string;
    switchFarm: string;
    noFarmMembership: string;
    account: string;
    platformAdmin: string;
  };

  // Demo Mode
  demo: {
    title: string;
    readOnly: string;
    restrictionsNote: string;
  };

  // Footer
  footer: {
    operations: string;
    dataNote: string;
  };

  // Dashboard
  dashboard: {
    title: string;
    overview: string;
    todayTasks: string;
    statistics: string;
    recentActivity: string;
    quickActions: string;
    alerts: string;
    upcomingTasks: string;
    summary: string;
    welcomeTitle: string;
    welcomeNoFarms: string;
    welcomeNoFarmsDesc: string;
    noActiveFarm: string;
    selectFarmDesc: string;
    herdStatus: string;
    totalAnimals: string;
    activeCases: string;
    pendingReminders: string;
    welfareScore: string;
    calfCareTracking: string;
    syncOverdue: string;
    syncing: string;
    noTasksToday: string;
    loadingDashboard: string;
    loadingPriorities: string;
    farmAccessDenied: string;
    tasksUnavailable: string;
    animalNeeds: string;
    animalsNeed: string;
    attention: string;
    upcoming: string;
    item: string;
    items: string;
    thisWeek: string;
    noUrgentTasks: string;
    activeFarm: string;
    inactiveFarm: string;
    farmDetailsLoading: string;
    selectedFarm: string;
    housing: string;
    role: string;
    actNow: string;
    refresh: string;
    welcomeTo: string;
    noFarmLinkedYet: string;
    noActiveFarmSelected: string;
    accountStartsZero: string;
    selectAccessibleFarm: string;
    yourUserId: string;
    userIdCopied: string;
    registerFirstFarm: string;
    openFarmSettings: string;
    
    // HerdStatusGrid component
    theHerd: string;
    theHerdAll: string;
    fullList: string;
    showingFirst: string;
    ofTotal: string;
    registeredAnimals: string;
    noAnimalsRegistered: string;
    addAnimals: string;
    herdStatusGrid: string;
    taskDue: string;
    fine: string;
    
    // TodayActionList component
    now: string;
    today: string;
    overdueSubtitle: string;
    todaySubtitle: string;
    weekSubtitle: string;
    allCaughtUpTitle: string;
    allCaughtUpDesc: string;
    recordBreedingEvent: string;
    viewAnimals: string;
    acknowledge: string;
    saving: string;
    viewReminder: string;
    copy: string;
    latestWelfareTier: string;
    unavailable: string;
    notRecorded: string;
    floorBreached: string;
    periodEnding: string;
    view: string;
    openRecoveryReminders: string;
    urgent: string;
    total: string;
    fromActiveFarmQueue: string;
    open: string;
    registeredCalves: string;
    listedForAdoption: string;
    calfCare: string;
    readOnlyAcknowledge: string;
    isReadOnly: string;
    quickWorkflows: string;
    welfare: string;
    breeding: string;
    recovery: string;
    adoption: string;
    milkBatchTraceability: string;
    farmDetailsUnavailable: string;
    recoveryCasesUnavailable: string;
    remindersUnavailable: string;
    animalListUnavailable: string;
    overdueSyncComplete: string;
    casesMarked: string;
    remindersCreated: string;
    failedToSyncOverdue: string;
    reminderAcknowledged: string;
    unableToAcknowledge: string;
    requestFailed: string;
  };
  
  welfare: {
    pageTitle: string;
    calculateTier: string;
    inspectorChecks: string;
    approvedRule: string;
    selectRule: string;
    periodStart: string;
    periodEnd: string;
    reproScore: string;
    reproScorePlaceholder: string;
    indicatorInputs: string;
    indicatorPlaceholder: string;
    calculateSnapshot: string;
    checkType: string;
    outcome: string;
    routineAudit: string;
    flaggedReview: string;
    drugCheck: string;
    calfCheck: string;
    verified: string;
    needsFollowup: string;
    notVerified: string;
    escalated: string;
    findings: string;
    findingsPlaceholder: string;
    recordFieldCheck: string;
    noApprovedRule: string;
    noFieldChecks: string;
    tierHistory: string;
    noTierHistory: string;
    ruleVersions: string;
    createRuleVersion: string;
    versionCode: string;
    ruleName: string;
    ruleNamePlaceholder: string;
    activePrinciples: string;
    deferredPrinciples: string;
    goldCutoff: string;
    silverCutoff: string;
    bronzeCutoff: string;
    createDraft: string;
    createDraftRule: string;
    approve: string;
    draft: string;
    approved: string;
    tier: string;
    periodEnding: string;
    calculatedAt: string;
    checkRecorded: string;
    failedToRecord: string;
    tierCalculated: string;
    failedToCalculate: string;
    ruleCreated: string;
    failedToCreate: string;
    ruleApproved: string;
    failedToApprove: string;
    loadingWelfare: string;
    confidence: string;
    criticalFloorBreached: string;
    yes: string;
    no: string;
    reasons: string;
    active: string;
    deferred: string;
    invalidIndicatorInputs: string;
    invalidJson: string;
  };

  reproductiveCare: {
    pageTitle: string;
    animalTimeline: string;
    manualVerifiedRecords: string;
    selectAnimal: string;
    recordEvent: string;
    eventType: string;
    occurredAt: string;
    notes: string;
    observedDetails: string;
    saving: string;
    recordEventButton: string;
    recordedEvents: string;
    noEventsRecorded: string;
    verify: string;
    flag: string;
    addComplication: string;
    openRecovery: string;
    complication: string;
    severity: string;
    noDescription: string;
    vetApproved: string;
    pendingVetApproval: string;
    approveVet: string;
    recordComplication: string;
    complicationCategory: string;
    selectCategory: string;
    description: string;
    clinicalObservations: string;
    cancel: string;
    recordComplicationButton: string;
    serviceAi: string;
    pregnancyCheck: string;
    calving: string;
    complicationEvent: string;
    mild: string;
    moderate: string;
    severe: string;
    unknown: string;
    registerAnimalFirst: string;
    eventRecorded: string;
    failedToRecord: string;
    eventMarked: string;
    failedToVerify: string;
    recoveryCaseOpened: string;
    unableToOpenRecovery: string;
    complicationRecorded: string;
    failedToRecordComplication: string;
    categoryApproved: string;
    approvalRemoved: string;
    failedToVerifyComplication: string;
    loadingBreedingRecords: string;
    failedToLoadContext: string;
    failedToLoadEvents: string;
  };

  calfcare: {
    pageTitle: string;
    myCalves: string;
    adoptionQueue: string;
    ngoDirectory: string;
    registerCalf: string;
    registerNgo: string;
    motherAnimal: string;
    selectMother: string;
    calfSex: string;
    male: string;
    female: string;
    unknown: string;
    bornAt: string;
    registerButton: string;
    registeredCalves: string;
    noCalves: string;
    born: string;
    addToAdoptionQueue: string;
    adoptionListings: string;
    noAdoptions: string;
    listedBy: string;
    ngo: string;
    handover: string;
    survival: string;
    claim: string;
    withdraw: string;
    ngoOrganizations: string;
    noNgos: string;
    viewMembers: string;
    ngoOrgName: string;
    region: string;
    registerNgoButton: string;
    calfRegistered: string;
    failedToRegister: string;
    addedToQueue: string;
    failedToAddQueue: string;
    adoptionWithdrawn: string;
    failedToWithdraw: string;
    ngoCreated: string;
    failedToCreateNgo: string;
    claimAdoption: string;
    selectNgo: string;
    notes: string;
    additionalNotes: string;
    cancel: string;
    confirmClaim: string;
    adoptionClaimed: string;
    failedToClaim: string;
    recordHandover: string;
    handoverNotes: string;
    confirmHandover: string;
    handoverRecorded: string;
    failedToRecordHandover: string;
    recordSurvival: string;
    survivalStatus: string;
    confirmedAlive: string;
    notVerified: string;
    concernFlagged: string;
    survivalNotes: string;
    confirmSurvival: string;
    survivalRecorded: string;
    failedToRecordSurvival: string;
    ngoMembers: string;
    addMember: string;
    noMembers: string;
    userId: string;
    role: string;
    ngoAdmin: string;
    ngoStaff: string;
    addButton: string;
    memberAdded: string;
    failedToAddMember: string;
    failedToLoadMembers: string;
    loadingCalfcare: string;
    failedToLoadCalfcare: string;
    registrationStatus: string;
    listingStatus: string;
    survivalCheckStatus: string;
    verifyNgo: string;
    ngoVerified: string;
    failedToVerifyNgo: string;
    verifiedNgoOrg: string;
    regionNotRecorded: string;
  };

  // Animals
  animals: {
    // Page header
    pageTitle: string;
    pageDescription: string;
    pageDescriptionFallback: string;
    totalBadge: string;
    registerAnimal: string;
    // Status badges
    deathPendingVet: string;
    statusActive: string;
    statusDeceased: string;
    // Counts breakdown
    showing: string;
    of: string;
    activeOnPage: string;
    cows: string;
    buffaloes: string;
    // Filter toolbar
    searchPlaceholder: string;
    searchAriaLabel: string;
    filterBySpecies: string;
    species: string;
    allSpecies: string;
    cow: string;
    buffalo: string;
    filterByStatus: string;
    status: string;
    allStatuses: string;
    active: string;
    transferred: string;
    sold: string;
    deceased: string;
    inactive: string;
    sortAscending: string;
    sortDescending: string;
    tagAZ: string;
    tagZA: string;
    clear: string;
    // Table headers
    animal: string;
    pashuAadhaarTag: string;
    speciesAndBreed: string;
    sex: string;
    dateOfBirth: string;
    action: string;
    // Data display
    notRecorded: string;
    breedNotRecorded: string;
    noTagRecorded: string;
    estimated: string;
    dob: string;
    animalFallback: string;
    // Sex values
    female: string;
    male: string;
    unknown: string;
    // Buttons
    open: string;
    openProfile: string;
    previous: string;
    next: string;
    cancel: string;
    // Pagination
    showingRange: string;
    // Empty states
    noMatchingAnimals: string;
    noMatchingDescription: string;
    noAnimalsYet: string;
    noAnimalsDescription: string;
    clearFilters: string;
    // Error states
    unableToLoad: string;
    failedToLoad: string;
    failedToRegister: string;
    // Toast messages
    animalRegistered: string;
    // Register dialog
    registerDialogTitle: string;
    registerDialogDescription: string;
    pashuAadhaarTagLabel: string;
    pashuAadhaarTagPlaceholder: string;
    animalNameLabel: string;
    animalNamePlaceholder: string;
    speciesLabel: string;
    sexLabel: string;
    breedLabel: string;
    breedPlaceholder: string;
    dobLabel: string;
    dobEstimated: string;
    registering: string;
    // Mobile list
    registeredAnimalsLabel: string;
  };

  // Reports
  reports: {
    title: string;
    generate: string;
    export: string;
    dateRange: string;
    reportType: string;
    category: string;
    status: string;
    filters: string;
    results: string;
    noReports: string;
    generating: string;
    downloadPdf: string;
    downloadExcel: string;
    animalReport: string;
    healthReport: string;
    productionReport: string;
    welfareReport: string;
  };

  // Smart Shed
  smartShed: {
    title: string;
    monitoring: string;
    liveView: string;
    alerts: string;
    behaviour: string;
    welfare: string;
    timeline: string;
    assessment: string;
    evidence: string;
    videoFeed: string;
    noVideo: string;
    recordingStatus: string;
    detecting: string;
    normal: string;
    attention: string;
  };

  // Breeding/Reproductive Care
  breeding: {
    title: string;
    events: string;
    insemination: string;
    pregnancy: string;
    calving: string;
    complications: string;
    schedule: string;
    history: string;
    nextEvent: string;
  };

  // Calf Care
  calfCare: {
    title: string;
    adoptions: string;
    survival: string;
    ngo: string;
    checkups: string;
    feeding: string;
    health: string;
    growth: string;
  };

  // Recovery
  recovery: {
    title: string;
    pageTitle: string;
    farmRecoveryCases: string;
    farmFollowupReminders: string;
    farmDrugDeclarations: string;
    privateEvidenceMedia: string;
    recoveryCases: string;
    reminders: string;
    drugDeclarations: string;
    privateMedia: string;
    mediaSubtitle: string;
    noCasesRecorded: string;
    caseId: string;
    animal: string;
    opened: string;
    updateCase: string;
    closeCase: string;
    closeCaseVet: string;
    followupsCount: string;
    scheduleFollowup: string;
    followupNotes: string;
    followupNotesPlaceholder: string;
    selectCaseToView: string;
    due: string;
    vetVerified: string;
    unverified: string;
    complete: string;
    cancel: string;
    verifyVet: string;
    syncOverdue: string;
    noRemindersRecorded: string;
    reminderType: string;
    scheduled: string;
    status: string;
    acknowledge: string;
    recordDrugDeclaration: string;
    declarationType: string;
    zeroOxytocinPledge: string;
    interventionDrugRecord: string;
    withdrawalNotice: string;
    other: string;
    drugName: string;
    drugNameOptional: string;
    declarationStatement: string;
    declarationStatementPlaceholder: string;
    submitDeclaration: string;
    noDeclarationsRecorded: string;
    verify: string;
    purpose: string;
    followupEvidence: string;
    prescription: string;
    fieldCheckEvidence: string;
    calfHandoverPhoto: string;
    calfSurvivalPhoto: string;
    fileLabel: string;
    uploading: string;
    uploadPrivateMedia: string;
    lookupMediaId: string;
    lookupMediaPlaceholder: string;
    lookupMedia: string;
    download: string;
    updateRecoveryCase: string;
    dueDate: string;
    saveChanges: string;
    planned: string;
    notVerified: string;
    recorded: string;
    caseClosed: string;
    failedToCloseCase: string;
    followupScheduled: string;
    failedToScheduleFollowup: string;
    followupCompleted: string;
    failedToCompleteFollowup: string;
    followupVerified: string;
    failedToVerifyFollowup: string;
    followupCancelled: string;
    failedToCancelFollowup: string;
    caseUpdated: string;
    failedToUpdateCase: string;
    mediaMetadataLoaded: string;
    mediaNotFound: string;
    declarationRecorded: string;
    failedToCreateDeclaration: string;
    declarationMarked: string;
    failedToVerifyDeclaration: string;
    privateMediaUploaded: string;
    mediaUploadFailed: string;
    unableToIssueDownloadUrl: string;
    privateMediaDeleted: string;
    unableToDeleteMedia: string;
    loadingRecovery: string;
    failedToLoadRecovery: string;
    failedToLoadFollowups: string;
    cancelFollowupConfirm: string;
  };

  // Traceability
  traceability: {
    title: string;
    batches: string;
    qrCodes: string;
    tracking: string;
    verification: string;
    scanQr: string;
    batchInfo: string;
    history: string;
  };

  // Forms
  forms: {
    fieldRequired: string;
    invalidEmail: string;
    invalidDate: string;
    invalidNumber: string;
    minLength: string;
    maxLength: string;
    saveChanges: string;
    discardChanges: string;
    unsavedChanges: string;
  };

  // States
  states: {
    empty: string;
    noResults: string;
    loadingPlaceholder: string;
    errorOccurred: string;
    tryAgain: string;
    noPermission: string;
    notFound: string;
  };

  // Date/Time
  dateTime: {
    today: string;
    yesterday: string;
    tomorrow: string;
    thisWeek: string;
    thisMonth: string;
    custom: string;
    from: string;
    to: string;
    selectDate: string;
  };

  // Actions
  actions: {
    viewDetails: string;
    editRecord: string;
    deleteRecord: string;
    downloadFile: string;
    shareLink: string;
    copyLink: string;
    addNote: string;
    viewHistory: string;
  };

  // Status messages
  messages: {
    savedSuccessfully: string;
    deletedSuccessfully: string;
    updatedSuccessfully: string;
    errorSaving: string;
    errorDeleting: string;
    errorLoading: string;
    confirmDelete: string;
    confirmAction: string;
    operationSuccess: string;
    operationFailed: string;
  };

  // Login page
  login: {
    // Headers and descriptions
    welcome: string;
    tagline: string;
    platformSubtitle: string;
    signIn: string;
    signUp: string;
    createAccount: string;
    resetYourPassword: string;
    chooseNewPassword: string;
    
    // Form labels
    emailLabel: string;
    emailPlaceholder: string;
    emailAddressLabel: string;
    passwordLabel: string;
    passwordPlaceholder: string;
    confirmPasswordLabel: string;
    confirmPasswordPlaceholder: string;
    fullNameLabel: string;
    fullNamePlaceholder: string;
    phoneLabel: string;
    phonePlaceholder: string;
    newPasswordLabel: string;
    newPasswordPlaceholder: string;
    confirmNewPasswordLabel: string;
    jwtLabel: string;
    jwtPlaceholder: string;
    
    // Buttons
    signInButton: string;
    signingIn: string;
    signUpButton: string;
    creatingAccount: string;
    sendResetLink: string;
    sendingLink: string;
    updatePassword: string;
    updatingPassword: string;
    verifyAndContinue: string;
    verifyingToken: string;
    returnToSignIn: string;
    backToSignIn: string;
    cancel: string;
    forgotPassword: string;
    
    // Tab labels
    emailAndPassword: string;
    es256JWT: string;
    
    // Demo section
    exploreDemoTitle: string;
    exploreDemoDescription: string;
    exploreDemoDescriptionDisabled: string;
    exploreDemoButton: string;
    
    // Descriptions
    signInDescription: string;
    signUpDescription: string;
    forgotPasswordDescription: string;
    resetPasswordDescription: string;
    resetPasswordDescriptionAccount: string;
    
    // Configuration messages
    supabaseRequired: string;
    supabaseRequiredFields: string;
    supabaseRequiredAlt: string;
    passwordRecoveryRequired: string;
    accountRegistrationRequired: string;
    accountRegistrationRequiredIn: string;
    
    // Success messages
    emailVerified: string;
    signedInTo: string;
    accountCreatedVerificationRequired: string;
    accountCreatedAndSignedIn: string;
    sessionVerified: string;
    passwordResetRequested: string;
    passwordUpdated: string;
    enteredDemoMode: string;
    enteredDemoModeSuffix: string;
    
    // Email confirmation
    verifyEmailTitle: string;
    verifyingEmailLink: string;
    passwordResetSentIf: string;
    passwordResetSentMessage: string;
    passwordUpdatedMessage: string;
    
    // Error messages
    invalidEmail: string;
    fullNameTooShort: string;
    passwordTooShort: string;
    newPasswordTooShort: string;
    passwordsDoNotMatch: string;
    signInFailed: string;
    accountCreationFailed: string;
    tokenVerificationFailed: string;
    unableToSendResetEmail: string;
    missingRecoveryLink: string;
    unableToUpdatePassword: string;
    unableToStartDemoSession: string;
    emailVerificationFailedManual: string;
    
    // Accessibility
    showPassword: string;
    hidePassword: string;
    showConfirmPassword: string;
    hideConfirmPassword: string;
  };

  // State views
  stateViews: {
    loadingRecords: string;
    unableToLoad: string;
    retry: string;
    noFarmTitle: string;
    noFarmDescription: string;
    restrictedAction: string;
    yourFarmRole: string;
    connectionIssue: string;
    couldNotReach: string;
    backendVerify: string;
  };
  animalDetail: {
    allAnimals: string;
    backToHerd: string;
    editProfile: string;
    issuePassport: string;
    transfer: string;
    reportDeath: string;
    active: string;
    deceased: string;
    breedNotRecorded: string;
    notRecorded: string;
    estimated: string;
    tag: string;
    pashuAadhaarTag: string;
    dateOfBirth: string;
    reproductiveEvents: string;
    interventionsLogged: string;
    deathReportAwaiting: string;
    reportedDate: string;
    recorded: string;
    reviewVerifyPrompt: string;
    vetMustVerify: string;
    verifyDeath: string;
    flag: string;
    timeline: string;
    reproductive: string;
    interventions: string;
    transfers: string;
    aiSummaries: string;
    noEventsRecorded: string;
    reproductiveHistory: string;
    openBreeding: string;
    noReproductiveEvents: string;
    eventType: string;
    occurred: string;
    notes: string;
    clinicalInterventions: string;
    addIntervention: string;
    noInterventionsLogged: string;
    interventionType: string;
    clinicalReason: string;
    outcome: string;
    verificationStatus: string;
    verifyIntervention: string;
    flagIntervention: string;
    transferHistory: string;
    noTransferHistory: string;
    transferDirection: string;
    fromFarm: string;
    toFarm: string;
    transferStatus: string;
    acceptTransfer: string;
    rejectTransfer: string;
    cancelTransfer: string;
    aiGeneratedSummaries: string;
    aiNoticeTitle: string;
    aiNoticeDescription: string;
    aiAriaLabel: string;
    askQuestion: string;
    noAiSummaries: string;
    questionPrompt: string;
    generateSummary: string;
    generatingSummary: string;
    generatedAt: string;
    citedRecordIds: string;
    editAnimalProfile: string;
    editDialogDescription: string;
    animalName: string;
    breed: string;
    cancel: string;
    saveChanges: string;
    recordIntervention: string;
    interventionDialogDescription: string;
    interventionTypeLabel: string;
    interventionTypePlaceholder: string;
    clinicalReasonLabel: string;
    outcomeLabel: string;
    optionalPlaceholder: string;
    recordInterventionButton: string;
    initiateTransfer: string;
    transferDialogDescription: string;
    destinationFarmLabel: string;
    uuidPlaceholder: string;
    notesLabel: string;
    initiateTransferButton: string;
    reportAnimalDeath: string;
    deathDialogDescription: string;
    dateTimeLabel: string;
    noteLabel: string;
    reportDeathButton: string;
    profileUpdated: string;
    failedToUpdate: string;
    interventionRecorded: string;
    failedToRecordIntervention: string;
    transferInitiated: string;
    failedToInitiateTransfer: string;
    deathReported: string;
    failedToReportDeath: string;
    deathMarked: string;
    failedToVerifyDeath: string;
    passportGenerated: string;
    unableToGeneratePassport: string;
    summaryGenerated: string;
    failedToGenerateSummary: string;
    interventionMarked: string;
    failedToVerifyIntervention: string;
    transferAccepted: string;
    transferRejected: string;
    transferCancelled: string;
    failedToAcceptTransfer: string;
    failedToRejectTransfer: string;
    failedToCancelTransfer: string;
    acceptTransferConfirm: string;
    rejectTransferConfirm: string;
    cancelTransferConfirm: string;
    unableToOpenProfile: string;
    animalNotFound: string;
    failedToLoadProfile: string;
    loadingProfile: string;
  };
}
